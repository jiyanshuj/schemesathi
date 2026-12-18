"""Review snapshots. Retrieval uses only the published scheme's own passages."""
import hashlib
import io
import os
import re
from datetime import date, datetime, timezone
from functools import lru_cache
from threading import Lock
from urllib.parse import urlsplit

import ssl
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

import truststore
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from eligibility_engine import ApprovalStatus, EligibilityEngine, EvaluationStatus


class Passage(BaseModel):
    url: str = Field(max_length=2048)
    title: str = Field(min_length=1, max_length=250)
    authority: str = Field(min_length=1, max_length=250)
    reference: str = Field(min_length=1, max_length=150)
    section: str = Field(min_length=1, max_length=200)
    page: int | None = Field(None, ge=1)
    quote: str = Field(min_length=10, max_length=2000)
    effective: date | None = None
    valid_until: date
    rule_ids: list[str] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)


def official(url):
    if not isinstance(url, str):
        return False
    try:
        u = urlsplit(url)
        return bool(u.scheme == "https" and not u.username and not u.password
                    and u.port in (None, 443) and "\\" not in url
                    and re.fullmatch(r"(?:[a-z0-9-]+\.)+(?:gov|nic)\.in", u.hostname or ""))
    except (ValueError, TypeError):
        return False


class _DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def text_of(url):
    """Use the system trust store, including intermediate CA discovery on Windows."""
    if not official(url):
        raise ValueError("Use a direct HTTPS government source")
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    opener = build_opener(ProxyHandler({}), _DirectOnly(), HTTPSHandler(context=context))
    request = Request(url, headers={"User-Agent": "SchemeSathi/1.0 (official scheme catalogue verification)"})
    with opener.open(request, timeout=15) as response:
        if response.status != 200:
            raise ValueError("Source unavailable")
        content = response.read(8_000_001)
        if len(content) > 8_000_000:
            raise ValueError("Source too large")
    if content.startswith(b"%PDF"):
        from pypdf import PdfReader
        pdf = PdfReader(io.BytesIO(content))
        if len(pdf.pages) > 200:
            raise ValueError("Document too long")
        return {n: page.extract_text() for n, page in enumerate(pdf.pages, 1)}
    soup = BeautifulSoup(content, "html.parser")
    text = soup.get_text(" ", strip=True)
    if urlsplit(url).hostname in {"pib.gov.in", "www.pib.gov.in"}:
        # PIB appends a dynamic counter and site timestamp after the release.
        text = re.split(r"(?:Visitor Counter|आगंतुक पटल)\s*:", text, maxsplit=1, flags=re.I)[0].rstrip()
    return {None: text}


def criteria(group):
    yield from group.conditions
    for child in group.subgroups:
        yield from criteria(child)


def validate_coverage(rules, passages):
    ids = [c.rule_id for c in criteria(rules.root_group)]
    docs = {d.doc_name for d in rules.required_documents}
    if any((c.min_value is not None and c.max_value is not None and c.min_value > c.max_value)
           or (c.min_date and c.max_date and c.min_date > c.max_date)
           or set(c.allowed_values or []) & set(c.excluded_values or []) for c in criteria(rules.root_group)):
        raise ValueError("Contradictory rule constraints")
    if not ids or len(ids) != len(set(ids)) or any(not c.is_clear for c in criteria(rules.root_group)):
        raise ValueError("Review all conditions and assign unique rule IDs")
    if set(ids) != {key for p in passages for key in p.rule_ids} or docs != {
            key for p in passages for key in p.documents}:
        raise ValueError("Provide evidence for every rule and required document")
    versions = {}
    for p in passages:
        if not official(p.url) or len(p.quote.strip()) < 10 or not all(x.strip() for x in (p.section, p.title, p.authority, p.reference)):
            raise ValueError("Invalid source")
        if p.valid_until < date.today() or (p.effective and p.effective > date.today()):
            raise ValueError("Evidence outside its effective period")
        for key in [*p.rule_ids, *p.documents, p.url]:
            if versions.setdefault(key, p.reference) != p.reference:
                raise ValueError("Conflicting evidence versions")
    for d in rules.required_documents:
        if d.guidance_url and not official(d.guidance_url):
            raise ValueError("Invalid document guidance URL")


def collect(doc, rules, passages):
    validate_coverage(rules, passages)
    sources = {}
    citations = []
    for p in passages:
        if p.url not in sources:
            sources[p.url] = text_of(p.url)
        page = sources[p.url].get(p.page, "")
        if " ".join(p.quote.split()) not in " ".join(page.split()):
            raise ValueError("The quoted text is absent from the specified page")
        citations.append(dict(p.model_dump(mode="json"), scheme_key=doc["scheme_key"],
                              state=doc.get("state"), rule_version=rules.rule_version,
                              content_hash=doc.get("content_hash"),
                              retrieved_at=datetime.now(timezone.utc).isoformat(),
                              page_hash=hashlib.sha256(page.encode()).hexdigest()))
    return citations


def verified(doc, rules):
    citations = doc.get("citations", [])
    try:
        if (not doc.get("published") or not citations or rules.approval_status != ApprovalStatus.APPROVED
                or rules.scheme_key != doc["scheme_key"] or doc.get("evidence_conflict")
                or doc.get("evidence_unavailable") or doc.get("approval_status") != "approved"):
            return []
        for c in citations:
            if (c["scheme_key"] != rules.scheme_key or c["rule_version"] != rules.rule_version
                    or c["state"] != doc.get("state") or c["content_hash"] != doc.get("content_hash")
                    or not c["page_hash"] or not c["retrieved_at"]):
                return []
        validate_coverage(rules, [Passage.model_validate(c) for c in citations])
        return citations
    except (ValueError, TypeError, KeyError):
        return []


def guidance(doc, rules, profile):
    engine = EligibilityEngine()
    citations = verified(doc, rules)
    # Versioned, scheme-specific follow-ups must never leak into other checks.
    prefix = f"{rules.scheme_key}:{rules.rule_version}:"
    local_answers = {key[len(prefix):]: value for key, value in profile.scheme_answers.items()
                     if key.startswith(prefix) and value is not None}
    if local_answers:
        profile = profile.model_copy(update={"scheme_answers": {**local_answers, **profile.scheme_answers}})
    result = engine.evaluate(rules, profile).model_dump(mode="json")
    result["citations"] = citations
    result["rule_version"] = rules.rule_version
    result["source_url"] = citations[0]["url"] if citations else None
    result["checklist"] = []
    result["criteria"] = []
    if not citations or result["status"] == EvaluationStatus.NEEDS_ADMIN_REVIEW:
        result.update(status="needs_more_information", original_eligibility_text=None, citations=[], source_url=None, match_percentage=0, is_application_open=False,
                      passed_conditions=[], failed_conditions=[], missing_information=[],
                      available_documents=[], missing_documents=[], mandatory_documents_missing=[],
                      explanation="Current reviewed official evidence is unavailable. Eligibility is uncertain.")
        return result
    for rule in criteria(rules.root_group):
        status, _, _, _ = engine._evaluate_criterion(rule, profile)
        result["criteria"].append(dict(rule_id=rule.rule_id, description=rule.description,
                                       status=status.value, mandatory=rule.is_mandatory,
                                       can_save_answer=rule.condition_type.value in ("custom", "date", "documents")
                                       and rule.field_name not in type(profile).model_fields,
                                       references=[i for i, p in enumerate(citations, 1) if rule.rule_id in p["rule_ids"]]))
    for d in rules.required_documents:
        result["checklist"].append(dict(name=d.doc_name, available=d.doc_name in result["available_documents"],
                                        guidance_url=d.guidance_url, description=d.description,
                                        required_at_application=d.mandatory_at_application))
    return result


@lru_cache(maxsize=1)
def load_model(folder):
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    options = dict(local_files_only=True, trust_remote_code=False)
    return (AutoTokenizer.from_pretrained(folder, **options),
            AutoModelForSeq2SeqLM.from_pretrained(folder, use_safetensors=True, **options).eval())


_inference = Lock()


def answer(question, citations):
    """Allow only exact spans of reviewed text. Never send a profile to inference."""
    terms = set(re.findall(r"\w+", question.casefold())) - {
        "a", "is", "the", "of", "to", "how", "can", "what", "are", "for", "i", "do", "this", "in"}
    def score(c):
        return len(terms.intersection(re.findall(r"\w+", c["quote"].casefold())))
    best = max(citations, key=score, default=None)
    if not best or not score(best):
        return {"answer": None, "citation": None, "mode": "unavailable"}
    quote = best["quote"]
    output = {"answer": quote, "citation": best, "mode": "excerpt"}
    folder = os.getenv("LOCAL_MODEL_DIR")
    if folder and _inference.acquire(blocking=False):
        try:
            tokenizer, model = load_model(folder)
            tokens = tokenizer(f"question: {question} context: {quote}", return_tensors="pt",
                               truncation=True, max_length=512)
            ids = model.generate(**tokens, max_new_tokens=60, do_sample=False)
            span = tokenizer.decode(ids[0], skip_special_tokens=True).strip()
            # Keep the full quote, including qualifications and exceptions, visible.
            if span and span in quote:
                output.update(mode="local", highlight=span)
        except Exception:
            pass  # Missing runtime or weights: retain the exact reviewed quotation.
        finally:
            _inference.release()
    return output

def recheck(collection, doc):
    """Refresh the exact reviewed snapshots. Never silently approve changed text."""
    changes = {"evidence_checked_at": datetime.now(timezone.utc)}
    try:
        pages = {}
        for citation in doc["citations"]:
            url = citation["url"]
            if url not in pages:
                pages[url] = text_of(url)
            page = pages[url][citation.get("page")]
            if hashlib.sha256(page.encode()).hexdigest() != citation["page_hash"]:
                changes["evidence_conflict"] = True
                break
        changes["evidence_unavailable"] = False
    except Exception:
        changes["evidence_unavailable"] = True
    collection.update_one({"_id": doc["_id"], "revision": doc["revision"], "published": True},
                          {"$set": changes})
    return changes


if __name__ == "__main__":
    from database import db
    catalogue = db[os.getenv("SCHEMES_COLLECTION", "schemes")]
    for record in catalogue.find({"published": True, "revision": {"$exists": True},
                                  "citations.0": {"$exists": True}}, {"history": 0}):
        recheck(catalogue, record)
