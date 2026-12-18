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


@lru_cache(maxsize=1)
def load_embedding_model(folder):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(folder, local_files_only=True, trust_remote_code=False)


_inference = Lock()
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "get", "have", "how", "i", "in", "is", "it", "me", "my",
    "of", "on", "or", "the", "this", "to", "what", "when", "where", "which", "who",
    # Common Hindi/Marathi/Indic stopwords
    "का", "की", "के", "को", "में", "से", "है", "हैं", "होता", "होती", "क्या", "कब", "कितना", "कितनी",
    "आहे", "आहेत", "काय", "कसे", "কি", "হয়", "છે", "શું", "என்ன", "எப்படி",
}

# Multilingual (English + Hindi + Marathi + Bengali + Gujarati + Tamil) civic concept lexicon
# Used for local zero-external-API passage retrieval without network calls.
_CIVIC_CONCEPTS: dict[str, set[str]] = {
    "farmer": {
        "farmer", "farmers", "agriculture", "agricultural", "kisan", "krishi", "krishak",
        "cultivator", "crop", "land", "holding", "khatauni", "किसान", "किसानों", "कृषि",
        "कृषक", "खेती", "भूमि", "शेतकरी", "शेती", "কৃষক", "কৃষি", "ખેડૂત", "ખેતી", "விவசாயி", "வேளாண்",
    },
    "income": {
        "income", "salary", "earning", "earnings", "wage", "wages",
        "lakh", "annual", "monthly", "ceiling", "threshold", "limit",
        "आय", "आमदनी", "वार्षिक", "मासिक", "उत्पन्न", "आर्थिक", "मर्यादा", "আয়", "বার্ষিক", "આવક", "વાર્ષિક", "வருமானம்",
    },
    "age": {
        "age", "aged", "years", "year", "yrs", "birthday", "dob", "birth", "minimum", "maximum",
        "older", "younger", "entry", "आयु", "उम्र", "वर्ष", "साल", "वय", "বয়স", "ઉંમર", "வயது",
    },
    "document": {
        "document", "documents", "certificate", "certificates", "card", "id", "proof", "record",
        "records", "aadhaar", "pan", "ration", "domicile", "caste", "marksheet", "passbook",
        "दस्तावेज", "दस्तावेज़", "प्रमाण", "प्रमाणपत्र", "कागज", "कागदपत्रे", "নথি", "সনদ", "દસ્તાવેજ", "પ્રમાણપત્ર", "ஆவணம்", "சான்றிতழ்", "சான்றிதழ்",
    },
    "student": {
        "student", "students", "scholarship", "education", "study", "school", "college",
        "university", "course", "enrolment", "enrolled", "institution", "merit", "tuition",
        "छात्र", "छात्रों", "छात्रवृत्ति", "विद्यार्थी", "शिक्षा", "पढ़ाई", "शिष्यवृत्ती", "শিক্ষার্থী", "বৃত্তি", "વિદ્યાર્થી", "શિષ્યવૃત્તિ", "மாணவர்", "கல்வி",
    },
    "disability": {
        "disability", "disabled", "pwd", "divyang", "udid", "handicapped", "percentage", "blind",
        "दिव्यांग", "विकलांग", "अपंग", "प्रतिবন্ধী", "প্রতিবন্ধী", "દિવ્યાંગ", "மாற்றுத்திறனாளி",
    },
    "women": {
        "woman", "women", "female", "girl", "girls", "widow", "maternity", "pregnant", "lady",
        "महिला", "महिलाओं", "बालिका", "स्त्री", "विधवा", "নারী", "মহিলা", "મહિલા", "સ્ત્રી", "பெண்", "மகளிர்",
    },
    "benefit": {
        "benefit", "benefits", "amount", "assistance", "aid", "grant", "stipend", "pension",
        "subsidy", "loan", "fellowship", "receive", "लाभ", "सहायता", "अनुदान", "पेंशन", "छात्रवृत्ति",
        "लाभ", "मदत", "पेन्शन", "সুবিধা", "সাহায্য", "પેશન", "સહાય", "લાભ", "உதவி", "நலன்",
    },
    "apply": {
        "apply", "application", "enroll", "enrol", "enrolment", "register", "registration",
        "portal", "online", "process", "steps", "deadline", "आवेदन", "पंजीकरण", "अर्ज",
        "आवेदन", "আবেদন", "અરજી", "விண்ணப்பம்",
    },
    "eligibility": {
        "eligible", "eligibility", "qualify", "criteria", "condition", "conditions", "resident",
        "domicile", "unorganised", "unorganized", "worker", "पात्र", "पात्रता", "योग्य", "शर्त",
        "पात्रता", "যোগ্য", "પાત્રતા", "தகுதி",
    },
}

_TERM_TO_CONCEPT: dict[str, set[str]] = {}
for _concept, _words in _CIVIC_CONCEPTS.items():
    for _w in _words:
        _TERM_TO_CONCEPT.setdefault(_w, set()).add(_concept)


def _stem(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokens_and_concepts(text: str) -> tuple[set[str], set[str], set[str]]:
    # Preserve Indic combining vowel signs/matras instead of splitting on `\w+`.
    chunks = re.findall(r"[^\s\.,;:!?\"'()\[\]{}/\\|<>₹]+", (text or "").casefold())
    raw = [t for t in chunks if t and t not in _STOP_WORDS]
    stems = {_stem(t) for t in raw}
    concepts = set()
    for t in raw:
        concepts.update(_TERM_TO_CONCEPT.get(t, ()))
        concepts.update(_TERM_TO_CONCEPT.get(_stem(t), ()))
    return set(raw), stems, concepts


def _char_ngrams(text: str, n: int = 3) -> set[str]:
    clean = re.sub(r"\s+", " ", (text or "").casefold()).strip()
    if len(clean) < n:
        return {clean} if clean else set()
    return {clean[i:i + n] for i in range(len(clean) - n + 1)}


def _score_citation(question: str, citation: dict) -> float:
    q_raw, q_stems, q_concepts = _tokens_and_concepts(question)
    if not q_raw and not q_concepts:
        return 0.0
    quote = str(citation.get("quote") or "")
    header = f"{citation.get('title', '')} {citation.get('section', '')}"
    c_raw, c_stems, c_concepts = _tokens_and_concepts(quote)
    h_raw, h_stems, h_concepts = _tokens_and_concepts(header)

    direct_stem_hits = len(q_stems & c_stems)
    header_stem_hits = len(q_stems & h_stems)
    matched_concepts = q_concepts & (c_concepts | h_concepts)
    concept_hits = len(matched_concepts)
    if direct_stem_hits == 0 and concept_hits == 0:
        return 0.0

    # Reward both number of matched concepts AND concept-term density in quote/header.
    concept_density = sum(
        1 for w in (c_raw | h_raw) if any(mc in _TERM_TO_CONCEPT.get(w, ()) for mc in matched_concepts)
    )
    score = (
        (direct_stem_hits * 2.0)
        + (concept_hits * 1.5)
        + (min(6, concept_density) * 0.6)
        + (header_stem_hits * 0.5)
    )
    q_ng = _char_ngrams(question)
    c_ng = _char_ngrams(quote)
    if q_ng and c_ng:
        score += len(q_ng & c_ng) / len(q_ng | c_ng)
    return score


def preload_local_models() -> dict[str, bool]:
    """Safely preload configured offline local model directories if present."""
    loaded = {"seq2seq": False, "embeddings": False}
    seq_dir = os.getenv("LOCAL_MODEL_DIR", "").strip()
    if seq_dir and os.path.isdir(seq_dir):
        try:
            load_model(seq_dir)
            loaded["seq2seq"] = True
        except Exception:
            pass
    emb_dir = os.getenv("LOCAL_EMBEDDING_DIR", "").strip()
    if emb_dir and os.path.isdir(emb_dir):
        try:
            load_embedding_model(emb_dir)
            loaded["embeddings"] = True
        except Exception:
            pass
    return loaded


def answer(question, citations):
    """Retrieve and extract strictly grounded spans from reviewed text. Never sends citizen profile externally."""
    if not citations:
        return {"answer": None, "citation": None, "mode": "unavailable"}

    scored = [(round(_score_citation(question, c), 4), idx, c) for idx, c in enumerate(citations)]
    candidates = [item for item in scored if item[0] > 0]
    if not candidates:
        return {"answer": None, "citation": None, "mode": "unavailable"}

    emb_dir = os.getenv("LOCAL_EMBEDDING_DIR", "").strip()
    if emb_dir and len(candidates) > 1:
        try:
            emb_model = load_embedding_model(emb_dir)
            q_vec = emb_model.encode(question, normalize_embeddings=True)
            c_vecs = emb_model.encode([c[2]["quote"] for c in candidates], normalize_embeddings=True)
            reranked = []
            for (lex_score, idx, c), vec in zip(candidates, c_vecs):
                cos = float(sum(float(a) * float(b) for a, b in zip(q_vec, vec)))
                reranked.append((round(lex_score + max(0.0, cos) * 2.0, 4), idx, c))
            candidates = reranked
        except Exception:
            pass

    best_score, _, best = max(candidates, key=lambda x: x[0])
    quote = best["quote"]
    _, _, q_concepts = _tokens_and_concepts(question)
    _, _, c_concepts = _tokens_and_concepts(f"{quote} {best.get('section', '')}")
    matched_concepts = sorted(q_concepts & c_concepts)

    output = {
        "answer": quote,
        "citation": best,
        "mode": "excerpt",
        "score": best_score,
        **({"matched_concepts": matched_concepts} if matched_concepts else {}),
    }

    folder = os.getenv("LOCAL_MODEL_DIR", "").strip()
    if folder and _inference.acquire(blocking=False):
        try:
            tokenizer, model = load_model(folder)
            tokens = tokenizer(f"question: {question} context: {quote}", return_tensors="pt",
                               truncation=True, max_length=512)
            ids = model.generate(**tokens, max_new_tokens=60, do_sample=False)
            span = tokenizer.decode(ids[0], skip_special_tokens=True).strip()
            # Keep full reviewed quotation visible; attach grounded highlight when span matches verbatim.
            if span:
                pos = quote.casefold().find(span.casefold())
                if pos != -1:
                    exact_span = quote[pos:pos + len(span)]
                    output.update(mode="local", highlight=exact_span)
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
