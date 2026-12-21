"""Lightweight, zero-dependency normalization for Indian states and union territories.

Shared across scraping, official source parsing, eligibility extraction, semantic verification,
citizen profiles, scheme matching, and state-specific document guidance without importing scraper
or network dependencies.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

CENTRAL = "Central"

# All 28 Indian States
STATES: Tuple[str, ...] = (
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)

# All 8 Union Territories
UNION_TERRITORIES: Tuple[str, ...] = (
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
)

STATES_AND_UTS: Tuple[str, ...] = STATES + UNION_TERRITORIES

# Abbreviations, historical names, punctuation variants, and multilingual names
# (normalized via _norm_state).
STATE_ALIASES: dict[str, str] = {
    # Postal / official abbreviations
    "ap": "Andhra Pradesh",
    "ar": "Arunachal Pradesh",
    "as": "Assam",
    "br": "Bihar",
    "cg": "Chhattisgarh",
    "ga": "Goa",
    "gj": "Gujarat",
    "hr": "Haryana",
    "hp": "Himachal Pradesh",
    "jh": "Jharkhand",
    "ka": "Karnataka",
    "kl": "Kerala",
    "mp": "Madhya Pradesh",
    "mh": "Maharashtra",
    "mn": "Manipur",
    "ml": "Meghalaya",
    "mz": "Mizoram",
    "nl": "Nagaland",
    "od": "Odisha",
    "or": "Odisha",
    "pb": "Punjab",
    "rj": "Rajasthan",
    "sk": "Sikkim",
    "tn": "Tamil Nadu",
    "ts": "Telangana",
    "tg": "Telangana",
    "tr": "Tripura",
    "up": "Uttar Pradesh",
    "uk": "Uttarakhand",
    "ua": "Uttarakhand",
    "wb": "West Bengal",
    "dl": "Delhi",
    "jk": "Jammu and Kashmir",
    "la": "Ladakh",
    "py": "Puducherry",
    "ch": "Chandigarh",
    "an": "Andaman and Nicobar Islands",
    "ld": "Lakshadweep",
    "dn": "Dadra and Nagar Haveli and Daman and Diu",
    "dd": "Dadra and Nagar Haveli and Daman and Diu",
    "dnhdd": "Dadra and Nagar Haveli and Daman and Diu",
    "dnh and dd": "Dadra and Nagar Haveli and Daman and Diu",
    # Historical / alternate official names
    "orissa": "Odisha",
    "pondicherry": "Puducherry",
    "uttaranchal": "Uttarakhand",
    "nct of delhi": "Delhi",
    "delhi nct": "Delhi",
    "new delhi": "Delhi",
    "national capital territory of delhi": "Delhi",
    "jammu kashmir": "Jammu and Kashmir",
    "andaman nicobar": "Andaman and Nicobar Islands",
    "andaman and nicobar": "Andaman and Nicobar Islands",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "chattisgarh": "Chhattisgarh",
    "maharastra": "Maharashtra",
    "gujrat": "Gujarat",
    "rajastan": "Rajasthan",
    "karnatak": "Karnataka",
    "telengana": "Telangana",
    "tamilnadu": "Tamil Nadu",
    "westbengal": "West Bengal",
    "uttarpradesh": "Uttar Pradesh",
    "madhyapradesh": "Madhya Pradesh",
    "andhrapradesh": "Andhra Pradesh",
    "himachalpradesh": "Himachal Pradesh",
    "arunachalpradesh": "Arunachal Pradesh",
}

# Strictly safe dotted/uppercase abbreviations for *contextual prose* extraction.
# Short words like "as", "or", "in", "up", "la", "ga" are NEVER matched lowercase in prose.
PROSE_ABBREVIATIONS: dict[str, str] = {
    "MP": "Madhya Pradesh",
    "M.P.": "Madhya Pradesh",
    "M.P": "Madhya Pradesh",
    "UP": "Uttar Pradesh",
    "U.P.": "Uttar Pradesh",
    "U.P": "Uttar Pradesh",
    "MH": "Maharashtra",
    "M.H.": "Maharashtra",
    "RJ": "Rajasthan",
    "R.J.": "Rajasthan",
    "GJ": "Gujarat",
    "G.J.": "Gujarat",
    "DL": "Delhi",
    "HR": "Haryana",
    "PB": "Punjab",
    "KA": "Karnataka",
    "TN": "Tamil Nadu",
    "T.N.": "Tamil Nadu",
    "AP": "Andhra Pradesh",
    "A.P.": "Andhra Pradesh",
    "TS": "Telangana",
    "TG": "Telangana",
    "UK": "Uttarakhand",
    "U.K.": "Uttarakhand",
    "WB": "West Bengal",
    "W.B.": "West Bengal",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "C.G.": "Chhattisgarh",
    "JH": "Jharkhand",
    "OD": "Odisha",
    "KL": "Kerala",
    "HP": "Himachal Pradesh",
    "H.P.": "Himachal Pradesh",
    "JK": "Jammu and Kashmir",
    "J&K": "Jammu and Kashmir",
    "J & K": "Jammu and Kashmir",
    "J.K.": "Jammu and Kashmir",
    "AR": "Arunachal Pradesh",
    "MN": "Manipur",
    "ML": "Meghalaya",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "SK": "Sikkim",
    "TR": "Tripura",
    "PY": "Puducherry",
    "CH": "Chandigarh",
    "LD": "Lakshadweep",
    "DNHDD": "Dadra and Nagar Haveli and Daman and Diu",
}

# Multilingual state names (Hindi, Marathi, Gujarati, Bengali, Tamil)
MULTILINGUAL_STATE_NAMES: dict[str, str] = {
    # Hindi / Marathi (Devanagari)
    "मध्य प्रदेश": "Madhya Pradesh",
    "मध्यप्रदेश": "Madhya Pradesh",
    "उत्तर प्रदेश": "Uttar Pradesh",
    "उत्तरप्रदेश": "Uttar Pradesh",
    "राजस्थान": "Rajasthan",
    "महाराष्ट्र": "Maharashtra",
    "गुजरात": "Gujarat",
    "बिहार": "Bihar",
    "हरियाणा": "Haryana",
    "पंजाब": "Punjab",
    "कर्नाटक": "Karnataka",
    "केरल": "Kerala",
    "तमिलनाडु": "Tamil Nadu",
    "तेलंगाना": "Telangana",
    "आंध्र प्रदेश": "Andhra Pradesh",
    "अरुणाचल प्रदेश": "Arunachal Pradesh",
    "असम": "Assam",
    "छत्तीसगढ़": "Chhattisgarh",
    "गोवा": "Goa",
    "हिमाचल प्रदेश": "Himachal Pradesh",
    "झारखंड": "Jharkhand",
    "मणिपुर": "Manipur",
    "मेघालय": "Meghalaya",
    "मिजोरम": "Mizoram",
    "नागालैंड": "Nagaland",
    "ओडिशा": "Odisha",
    "उड़ीसा": "Odisha",
    "सिक्किम": "Sikkim",
    "त्रिपुरा": "Tripura",
    "उत्तराखंड": "Uttarakhand",
    "पश्चिम बंगाल": "West Bengal",
    "दिल्ली": "Delhi",
    "जम्मू और कश्मीर": "Jammu and Kashmir",
    "लद्दाख": "Ladakh",
    "पुदुचेरी": "Puducherry",
    "चंडीगढ़": "Chandigarh",
    "लक्षद्वीप": "Lakshadweep",
    # Gujarati
    "ગુજરાત": "Gujarat",
    "રાજસ્થાન": "Rajasthan",
    "મહારાષ્ટ્ર": "Maharashtra",
    "મધ્ય પ્રદેશ": "Madhya Pradesh",
    "ઉત્તર પ્રદેશ": "Uttar Pradesh",
    "દિલ્હી": "Delhi",
    # Bengali
    "পশ্চিমবঙ্গ": "West Bengal",
    "মধ্যপ্রদেশ": "Madhya Pradesh",
    "উত্তরপ্রদেশ": "Uttar Pradesh",
    "রাজস্থান": "Rajasthan",
    "মহারাষ্ট্র": "Maharashtra",
    "গুজরাট": "Gujarat",
    "দিল্লি": "Delhi",
    "অসম": "Assam",
    "ত্রিপুরা": "Tripura",
    "ওড়িশা": "Odisha",
    # Tamil
    "தமிழ்நாடு": "Tamil Nadu",
    "கேரளா": "Kerala",
    "கர்நாடகா": "Karnataka",
    "ஆந்திரப் பிரதேசம்": "Andhra Pradesh",
    "தெலுங்கானா": "Telangana",
    "மத்தியப் பிரதேசம்": "Madhya Pradesh",
    "மகாராஷ்டிரா": "Maharashtra",
    "ராஜஸ்தான்": "Rajasthan",
    "குஜராத்": "Gujarat",
    "புதுச்சேரி": "Puducherry",
    "டெல்லி": "Delhi",
}

_CANON_LOOKUP: dict[str, str] = {}


def _norm_state(value: str) -> str:
    value = re.sub(r"[.]", "", (value or "").casefold().replace("&", " and "))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", value).split())


for _s in STATES_AND_UTS:
    _CANON_LOOKUP[_norm_state(_s)] = _s
for _alias, _target in STATE_ALIASES.items():
    _CANON_LOOKUP[_norm_state(_alias)] = _target

# Note: "or" is intentionally excluded from single-call resolve_state_name fragments
# to match legacy expectation that bare "or" stays unresolved.
_UNAMBIGUOUS_RESOLVE_ALIASES = {k: v for k, v in STATE_ALIASES.items() if k not in ("or", "as", "la", "dn", "dd")}

_CENTRAL_ALIASES = frozenset({"central", "all india", "national", "centre", "union", "india", "all", "all states"})


def canonical_state(value: Optional[str]) -> Optional[str]:
    """Normalize a state/UT name, abbreviation, historical name, or multilingual name to canonical form.

    Returns ``CENTRAL`` for Central/All-India values, the canonical name for any of the
    28 states or 8 UTs, or ``None`` if unrecognized/ambiguous.
    """
    if not value or not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    # Multilingual exact match (before stripping non-ASCII)
    ml = re.sub(r"\s+", " ", stripped)
    if ml in MULTILINGUAL_STATE_NAMES:
        return MULTILINGUAL_STATE_NAMES[ml]
    # Remove trailing "(nct)" style qualifier
    stripped_no_nct = re.sub(r"\s*\(\s*nct\s*\)\s*$", "", stripped, flags=re.I)
    key = _norm_state(stripped_no_nct)
    if not key:
        return None
    if key in _CENTRAL_ALIASES:
        return CENTRAL
    if key in _CANON_LOOKUP:
        return _CANON_LOOKUP[key]
    return resolve_state_name(stripped_no_nct, STATES_AND_UTS)


def resolve_state_name(state: str, available: Iterable[str] = STATES_AND_UTS) -> Optional[str]:
    """Resolve a user/worker supplied state to exactly one available state, or None.

    Case, punctuation and '&'/'and' are ignored; common abbreviations (MP, UP...) and
    multilingual names are supported. A fragment is accepted only when exactly one state
    matches, so 'Pradesh' stays unresolved. Ambiguous English words like 'or'/'as' stay
    unresolved.
    """
    if not state or not isinstance(state, str):
        return None
    ml = re.sub(r"\s+", " ", state.strip())
    if ml in MULTILINGUAL_STATE_NAMES:
        target = MULTILINGUAL_STATE_NAMES[ml]
        names_map = {_norm_state(name): name for name in available}
        return names_map.get(_norm_state(target))
    key = _norm_state(state)
    if not key:
        return None
    if key in ("central", "all india", "national", "centre", "union", "india"):
        return CENTRAL
    names = {_norm_state(name): name for name in available}
    if key in names:
        return names[key]
    alias = _UNAMBIGUOUS_RESOLVE_ALIASES.get(key)
    if alias and _norm_state(alias) in names:
        return names[_norm_state(alias)]
    if len(key) < 4:
        return None
    words = f" {key} "
    candidates = {
        name for norm, name in names.items()
        if norm.startswith(key + " ") or f" {key} " in f" {norm} " or norm.startswith(key)
        or f" {norm} " in words
    }
    return candidates.pop() if len(candidates) == 1 else None


def same_state(a: Optional[str], b: Optional[str]) -> bool:
    """Return True when both values normalize to the same state/UT (e.g. 'MP' and 'Madhya Pradesh')."""
    ca = canonical_state(a)
    cb = canonical_state(b)
    return bool(ca and cb and ca == cb)


# --------------------------------------------------------------------------- #
# Contextual prose detection (never confuses "up to" with Uttar Pradesh)
# --------------------------------------------------------------------------- #
_FULL_NAMES_FOR_RE = sorted(
    set(STATES_AND_UTS) | {"Orissa", "Pondicherry", "Uttaranchal", "NCT of Delhi", "Andaman & Nicobar Islands"},
    key=len,
    reverse=True,
)
_FULL_STATE_PAT = re.compile(
    r"\b(" + "|".join(re.escape(s) for s in _FULL_NAMES_FOR_RE) + r")\b",
    re.I,
)
_PROSE_ABBR_PAT = re.compile(
    r"(?<![A-Za-z0-9/])(" + "|".join(sorted((re.escape(a) for a in PROSE_ABBREVIATIONS), key=len, reverse=True)) + r")(?![A-Za-z0-9])"
)
_ML_STATE_PAT = re.compile(
    "(" + "|".join(sorted((re.escape(k) for k in MULTILINGUAL_STATE_NAMES), key=len, reverse=True)) + ")"
)

# Residence/domicile framing surrounding a state mention
_RESIDENCE_BEFORE = re.compile(
    r"\b(?:resident\w*|domicile\w*|native\w*|permanent\s+resident\w*|bona\s*fide\s+(?:resident|citizen)\w*|"
    r"belong\w*\s+to|living\s+in|residing\s+in|citizens?\s+of|applicants?\s+(?:of|from|in)|state\s+of)\b[^.;]{0,45}$",
    re.I,
)
_RESIDENCE_AFTER = re.compile(
    r"^\s*(?:state\s+)?(?:resident|domicile|native|citizen)s?\b|^\s*(?:only)\b",
    re.I,
)
_ML_RESIDENCE_CTX = re.compile(r"(?:निवासी|रहवासी|अधिवास|রহিবাসী|বাসিন্দা|રહેવાસી|નિવાસી|வசிப்பவர்|குடியிருப்பாளர்)")
_BOILERPLATE_RE = re.compile(
    r"\b(?:rni\s+no|series\s+i+\s+no|g-2/rnp|gr/rnp|official\s+gazette|published\s+by\s+authority|"
    r"governor\s+of|by\s+order\s+and\s+in\s+the\s+name|government\s+of\s+[a-z\s]+notification)\b",
    re.I,
)
_NEG_STATE_BEFORE = re.compile(
    r"\b(?:not\s+eligible|ineligible|outside|other\s+than|except|excluding|non-?resident)\b[^.;]{0,25}$",
    re.I,
)
_ALL_INDIA_RE = re.compile(r"\b(?:all\s+india|across\s+india|any\s+state\s+of\s+india|all\s+states(?:\s+and\s+(?:uts|union\s+territories))?)\b", re.I)


@dataclass(frozen=True)
class StateMention:
    state: str          # Canonical state/UT name
    raw: str            # Raw matched text
    span: Tuple[int, int]
    is_residence: bool  # True when framed as domicile/residence eligibility
    negated: bool       # True when excluded ("outside MP", "except MP")


def find_state_mentions_in_text(text: str, *, require_residence_context: bool = False) -> List[StateMention]:
    """Find canonical Indian state/UT mentions in official text without false positives.

    - Matches full state names, historical names, multilingual names, and uppercase/dotted
      abbreviations (e.g. 'MP', 'M.P.', 'U.P.').
    - Never matches lowercase English words like 'up' in 'income up to ₹2 lakh'.
    - Rejects Gazette/authority boilerplate when determining residence eligibility.
    """
    if not text:
        return []
    is_boilerplate = bool(_BOILERPLATE_RE.search(text))
    found: List[StateMention] = []
    seen_spans: set[Tuple[int, int]] = set()

    def _add(canon: str, raw: str, start: int, end: int, is_ml: bool = False) -> None:
        if any(not (end <= s or start >= e) for s, e in seen_spans):
            return
        before = text[max(0, start - 60):start]
        after = text[end:min(len(text), end + 35)]
        # Guard against "M.P." meaning "Member of Parliament" when not in residence context
        if raw.strip(".").upper() == "MP" and re.search(r"\b(?:member|ex-?mp|sitting\s+mp|mp/mla|mla/mp|mps?\s+and\s+mlas?|former\s+mp)\b", before[-20:] + " " + raw + " " + after[:20], re.I):
            return
        # Guard against "UK" meaning United Kingdom if clearly foreign context
        if raw.strip(".").upper() == "UK" and re.search(r"\b(?:united\s+kingdom|london|british)\b", before + " " + after, re.I):
            return
        # Guard against "UP" in ALL-CAPS headings like "SIGN UP", "SET UP", "TOP UP", "UP TO"
        if raw == "UP" and (re.match(r"^\s*TO\b", after) or re.search(r"\b(?:SIGN|SET|TOP|FOLLOW|PICK|SUM|BUILD|BACK|BRING|OPEN|KEEP|STAND|START|GROW|SPEED|SCALE)\s+$", before)):
            return
        negated = bool(_NEG_STATE_BEFORE.search(before))
        is_res = False
        if not is_boilerplate:
            if is_ml:
                is_res = bool(_ML_RESIDENCE_CTX.search(before + " " + after)) or bool(_RESIDENCE_BEFORE.search(before))
            else:
                # Check direct local residence context, allowing lists like "MP and Rajasthan"
                is_res = bool(_RESIDENCE_BEFORE.search(before) or _RESIDENCE_AFTER.search(after))
                if not is_res and found and start - found[-1].span[1] <= 20:
                    between = text[found[-1].span[1]:start]
                    if re.fullmatch(r"\s*(?:,|/|and|or)\s*", between, re.I):
                        is_res = found[-1].is_residence
        if require_residence_context and not is_res:
            return
        seen_spans.add((start, end))
        found.append(StateMention(state=canon, raw=raw, span=(start, end), is_residence=is_res, negated=negated))

    # 1. Full English/historical names first (longest match wins)
    for m in _FULL_STATE_PAT.finditer(text):
        raw = m.group(1)
        canon = canonical_state(raw)
        if canon and canon != CENTRAL:
            _add(canon, raw, m.start(), m.end())

    # 2. Multilingual names
    for m in _ML_STATE_PAT.finditer(text):
        raw = m.group(1)
        canon = MULTILINGUAL_STATE_NAMES.get(raw)
        if canon:
            _add(canon, raw, m.start(), m.end(), is_ml=True)

    # 3. Case-sensitive uppercase/dotted abbreviations only (never lowercase "up"!)
    for m in _PROSE_ABBR_PAT.finditer(text):
        raw = m.group(1)
        canon = PROSE_ABBREVIATIONS.get(raw)
        if canon:
            _add(canon, raw, m.start(), m.end())

    found.sort(key=lambda x: x.span[0])
    # Propagate residence flag backward/forward within tight coordination lists:
    # e.g. "MP and Rajasthan residents"
    if len(found) > 1:
        updated = list(found)
        for i in range(len(updated) - 2, -1, -1):
            cur, nxt = updated[i], updated[i + 1]
            if not cur.is_residence and nxt.is_residence and nxt.span[0] - cur.span[1] <= 20:
                between = text[cur.span[1]:nxt.span[0]]
                if re.fullmatch(r"\s*(?:,|/|and|or)\s*", between, re.I) and not is_boilerplate:
                    updated[i] = StateMention(cur.state, cur.raw, cur.span, True, cur.negated)
        found = updated
    return found


def is_all_india_text(text: str) -> bool:
    return bool(_ALL_INDIA_RE.search(text or ""))
