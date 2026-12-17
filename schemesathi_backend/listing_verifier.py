"""Verify scheme identity only. A title is never evidence for an eligibility rule."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import re
from urllib.parse import urlsplit

from official_sources import candidate_links, public_url, sha
from scheme_updater_worker import build_scheme_doc
from state_directories import DIRECTORIES

PENDING = ("pending_review", "needs_admin_review")
WORD = re.compile(r"[^\W_]+|&")
RETIRED = re.compile(r"\b(discontinued|superseded|withdrawn|abolished|terminated|defunct)\b", re.I)


def token(match):
    word = match.group()
    return "and" if word == "&" else word.casefold()


def tokens(name):
    return tuple(map(token, WORD.finditer(name)))


def titles(name, state):
    """Ignore typography, a trailing jurisdiction or a parenthetical acronym only."""
    names = {tokens(name)}
    base = re.sub(r"\s*\([A-Z][A-Z.-]{1,11}\)\s*$", "", name)
    if state != "Central":
        base = re.sub(r"\s*(?:[-–—]\s*|\()" + re.escape(state) + r"\)?\s*$", "", base, flags=re.I)
    names.add(tokens(base))
    return {t for t in names if len(t) >= 2 and len(" ".join(t)) >= 14}


def eligible_candidate(doc):
    if (doc.get("approval_status") not in PENDING or doc.get("published")
            or doc.get("is_active") is not True or doc.get("revision")
            or doc.get("evidence_conflict") or doc.get("evidence_unavailable")):
        return "review_required"
    if doc.get("official_expiry_date") and doc["official_expiry_date"] < date.today().isoformat():
        return "expired"
    original = build_scheme_doc(doc["state"], doc["data"])
    if (not original or original.content_hash != doc.get("content_hash")
            or original.key != doc["scheme_key"] or original.name != doc["name"]):
        return "changed"
    if RETIRED.search(doc["name"]) or any(int(y) < date.today().year for y in
            re.findall(r"\b(20\d\d)\s*[-/]\s*(?:20)?\d\d\b", doc["name"])):
        return "dated_or_retired"
    return None


def usable(page, now):
    try:
        checked = datetime.fromisoformat(page["checked_at"])
        return (not page.get("error") and public_url(page["url"]) == page["url"]
                and timedelta() <= now - checked <= timedelta(hours=24)
                and page["sha256"] == sha("\n".join(page["pages"])))
    except (KeyError, TypeError, ValueError):
        return False


def verify(docs, pages, now=None):
    now = now or datetime.now(timezone.utc)
    reasons, links, aliases = {}, {}, {}
    states = defaultdict(set)
    frequency = Counter()
    nationwide = {(doc["name"], doc["data"].get("slug")) for doc in docs if doc["state"] == "Central"}
    for doc in docs:
        key = doc["scheme_key"]
        links[key] = set(candidate_links(doc))
        for url in links[key]:
            states[urlsplit(url).hostname].add(doc["state"])
        problem = eligible_candidate(doc)
        if doc["data"].get("level") == "Central" and doc["state"] != "Central":
            identity = doc["name"], doc["data"].get("slug")
            problem = "duplicate_central" if identity in nationwide else "inconsistent_level"
        if problem:
            reasons[key] = problem
            continue
        names = titles(doc["name"], doc["state"])
        aliases[key] = names
        frequency.update((doc["state"], title) for title in names)

    starts = defaultdict(list)
    for doc in docs:
        key = doc["scheme_key"]
        if key in reasons:
            continue
        for name in sorted(aliases[key]):
            if frequency[doc["state"], name] == 1:
                starts[name[:2]].append((name, key, doc["state"]))
        if not aliases[key]:
            reasons[key] = "short_title"
        elif all(frequency[doc["state"], t] > 1 for t in aliases[key]):
            reasons[key] = "ambiguous_title"

    matches, scores = {}, {}
    checked_urls = set()
    for url, page in sorted(pages.items()):
        if page.get("url") != url or not usable(page, now):
            continue
        checked_urls.add(url)
        host = urlsplit(url).hostname
        scope = DIRECTORIES.get(url)
        jurisdictions = {scope} if scope else states[host]
        headings = {tokens(entry[0]): (index, entry[0])
                    for index, entry in enumerate(page.get("entries", []), 1)}
        for number, text in enumerate(page["pages"], 1):
            spans = list(WORD.finditer(text))
            words = tuple(map(token, spans))
            for i in range(len(words) - 1):
                for title, key, state in starts.get(words[i:i + 2], ()):
                    end = i + len(title)
                    if words[i:end] != title:
                        continue
                    direct = url in links[key]
                    if scope and scope != "National directory" and state != scope:
                        continue
                    if scope == "National directory":
                        if state != "Central" and not set(tokens(state)).issubset(title):
                            continue
                    elif not direct and jurisdictions != {state}:
                        continue
                    elif state != "Central" and len(states[host]) > 1 and not scope:
                        if not set(tokens(state)).issubset(words):
                            continue
                    heading = title in headings
                    if not heading and (len(title) < 4 or len(" ".join(title)) < 22):
                        continue
                    if not (heading or direct) and len(title) < 6:
                        continue
                    if not heading and not direct and words[end:end + 1] in {("for",), ("of",), ("to",)}:
                        continue
                    start_pos, end_pos = spans[i].start(), spans[end - 1].end()
                    if RETIRED.search(text[max(start_pos - 90, 0):end_pos + 90]):
                        continue
                    score = (heading, direct, len(title), bool(scope))
                    if key in scores and scores[key] >= score:
                        continue
                    entry_number, quote = headings.get(title, (None, text[start_pos:end_pos]))
                    checked = datetime.fromisoformat(page["checked_at"])
                    matches[key] = dict(
                        url=url, authority=host, source_title=page["title"] or None,
                        quote=quote, section="directory_entry" if heading else "text",
                        page=number if page.get("pdf") else None, entry=entry_number,
                        offset=None if heading else start_pos,
                        source_sha256=page["sha256"], checked_at=checked,
                        valid_until=checked + timedelta(days=30),
                    )
                    scores[key] = score
    # Some PDFs repeat the contents-page title with a trailing "Scheme" in the body.
    # Collapse these only when both matches refer to the same source and jurisdiction.
    seen = set()
    for doc in sorted(docs, key=lambda d: -len(d["name"])):
        key = doc["scheme_key"]
        if key not in matches:
            continue
        title = tokens(doc["name"])
        identity = (doc["state"], matches[key]["url"], title[:-1] if title[-1] == "scheme" else title)
        if identity in seen:
            del matches[key]
            reasons[key] = "duplicate_listing"
        seen.add(identity)
    for key, sources in links.items():
        if key not in matches and key not in reasons:
            reasons[key] = ("no_independent_link" if not sources else
                            "sources_unavailable" if not sources & checked_urls else "no_title_match")
    return matches, reasons
