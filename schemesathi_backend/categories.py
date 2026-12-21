"""Centralized normalization for occupations, employment statuses, categorical fields,
boolean polarity answers, education tiers, and Indian currency/income values & ranges.

Preserves important semantic distinctions:
- An agricultural worker / landless labourer is NOT automatically a land-owning farmer.
- Registration requirements remain separate from occupation.
- Explicit False/No/0 answers are preserved (never collapsed to None/missing).
- Income ranges never collapse to midpoints.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Tuple


# --------------------------------------------------------------------------- #
# Boolean / Polarity normalization
# --------------------------------------------------------------------------- #
_TRUE_TOKENS = frozenset({"yes", "y", "true", "1", "हाँ", "हां", "होय", "হ্যাঁ", "હા", "ஆம்"})
_FALSE_TOKENS = frozenset({"no", "n", "false", "0", "नहीं", "नाही", "না", "ના", "இல்லை"})
_UNKNOWN_TOKENS = frozenset({
    "", "unknown", "not sure", "not provided", "prefer not to disclose",
    "unanswered", "na", "n/a", "pending", "in_progress", "in progress", "none", "null",
})


def normalize_bool_answer(value: Any) -> Optional[bool]:
    """Convert an explicit boolean/yes-no answer to True/False; preserve None for unknown/unanswered."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if math.isnan(value):
            return None
        if value == 1:
            return True
        if value == 0:
            return False
        return None
    raw = re.sub(r"\s+", " ", str(value)).strip().casefold()
    if raw in _TRUE_TOKENS:
        return True
    if raw in _FALSE_TOKENS:
        return False
    if raw in _UNKNOWN_TOKENS or raw.startswith(("not sure", "unknown", "not provided")):
        return None
    return None


def is_unknown_value(value: Any) -> bool:
    """True only when a value is genuinely missing/unknown. Explicit False and 0 are NOT unknown."""
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return not math.isfinite(float(value))
    raw = re.sub(r"\s+", " ", str(value)).strip().casefold()
    return raw in _UNKNOWN_TOKENS or raw.startswith(("not sure", "unknown", "not provided"))


# --------------------------------------------------------------------------- #
# Occupation & Employment normalization
# --------------------------------------------------------------------------- #
# Each key is a canonical occupation/employment status.
# IMPORTANT: agricultural_worker is deliberately SEPARATE from farmer.
#            registered_worker is deliberately SEPARATE from generic worker.
#            government_employee is deliberately SEPARATE from employed.
OCCUPATION_LEXICON: dict[str, Tuple[str, ...]] = {
    "agricultural_worker": (
        "agricultural worker", "agricultural workers", "agricultural labourer", "agricultural labourers",
        "agricultural laborer", "agricultural laborers", "farm labourer", "farm laborer",
        "farm worker", "farm workers", "landless labourer", "landless laborer",
        "landless agricultural", "khet majdoor", "khet mazdoor", "krishi shramik",
        "खेत मजदूर", "कृषि श्रमिक", "शेतमजूर", "কৃষি শ্রমিক", "ખેતમજૂર", "விவசாயத் தொழிலாளி",
    ),
    "farmer": (
        "farmer", "farmers", "cultivator", "cultivators", "agriculturalist", "agriculturist",
        "kisan", "krishak", "landholding farmer", "land-holding farmer", "marginal farmer",
        "small farmer", "किसान", "किसानों", "कृषक", "काश्तकार", "शेतकरी", "কৃষক", "ખેડૂત", "விவசாயி", "விவசாயிகள்",
    ),
    "tenant_farmer": (
        "tenant farmer", "tenant farmers", "sharecropper", "sharecroppers", "bataidar",
        "बटाईदार", "किराएदार किसान",
    ),
    "student": (
        "student", "students", "enrolled student", "vidyarthi", "scholar", "school student",
        "college student", "university student", "learner",
        "छात्र", "छात्रा", "छात्रों", "विद्यार्थी", "শিক্ষার্থী", "વિદ્યાર્થી", "மாணவர்", "மாணவி",
    ),
    "government_employee": (
        "government employee", "government employees", "govt employee", "govt employees",
        "govt. employee", "govt. employees", "government servant", "government servants",
        "govt servant", "public sector employee", "public sector staff", "civil servant",
        "state government employee", "central government employee", "psu employee",
        "सरकारी कर्मचारी", "शासकीय कर्मचारी", "সরকারি কর্মচারী", "સરકારી કર્મચારી", "அரசு ஊழியர்",
    ),
    "unemployed": (
        "unemployed", "job seeker", "job seekers", "jobseeker", "jobseekers",
        "without employment", "not employed", "unemployed youth", "berozgar",
        "बेरोजगार", "बेरोज़गार", "বেকার", "બેરોજગાર", "வேலையில்லாதவர்",
    ),
    "self_employed": (
        "self-employed", "self employed", "selfemployed", "freelancer", "own account worker",
        "स्वरोजगार", "स्वयंरोजगार", "স্বনির্ভর", "સ્વરોજગાર", "சுயதொழில்",
    ),
    "business_owner": (
        "business owner", "business owners", "entrepreneur", "entrepreneurs",
        "businessperson", "business", "trader", "traders", "shopkeeper", "msme owner",
        "vyapari", "udyami", "व्यवसायी", "उद्यमी", "व्यापारी", "ব্যবসায়ী", "વેપારી", "தொழிலதிபர்",
    ),
    "artisan": (
        "artisan", "artisans", "craftsman", "craftsmen", "craftsperson", "weaver", "weavers",
        "handloom worker", "potter", "carpenter", "blacksmith", "goldsmith", "shilpkar", "karigar",
        "कारीगर", "शिल्पकार", "बुनकर", "कारागीर", "কারিগর", "કારીગર", "கைவினைஞர்",
    ),
    "homemaker": (
        "homemaker", "homemakers", "housewife", "housewives", "home maker",
        "गृहिणी", "গৃহিণী", "ગૃહિણી", "இல்லத்தரசி",
    ),
    "senior_citizen": (
        "senior citizen", "senior citizens", "elderly citizen", "aged person",
        "वरिष्ठ नागरिक", "ज्येष्ठ नागरिक", "প্রবীণ নাগরিক", "વરિષ્ઠ નાગરિક", "மூத்த குடிமகன்",
    ),
    "registered_worker": (
        "registered worker", "registered workers", "construction worker", "construction workers",
        "unorganised worker", "unorganized worker", "unorganised sector worker", "unorganized sector worker",
        "building worker", "bocw worker", "shramik", "karmakaar", "labour card holder",
        "पंजीकृत श्रमिक", "निर्माण श्रमिक", "असंगठित श्रमिक", "कामगार", "নিবন্ধিত শ্রমিক", "નોંધાયેલ કામદાર", "பதிவு செய்யப்பட்ட தொழிலாளி",
    ),
    "worker": (
        "worker", "workers", "labourer", "laborer", "labour", "labor", "daily wage",
        "daily wager", "manual worker", "श्रमिक", "मजदूर", "मज़दूर", "শ্রমিক", "કામદાર", "தொழிலாளி",
    ),
    "employed": (
        "employed", "employee", "employees", "salaried", "salaried employee", "private employee",
        "working professional", "regular employee", "wage earner", "job holder",
        "कर्मचारी", "नौकरीपेशा", "বেতনভুক্ত", "નોકરીયાત", "ஊழியர்",
    ),
}

# Exact order ensures specific categories match before broader ones.
_OCC_ORDER: Tuple[str, ...] = (
    "agricultural_worker",
    "tenant_farmer",
    "government_employee",
    "registered_worker",
    "unemployed",
    "self_employed",
    "business_owner",
    "artisan",
    "homemaker",
    "senior_citizen",
    "student",
    "farmer",
    "worker",
    "employed",
)

# Precompiled word-boundary regexes (ASCII terms use \b; Indic terms match directly with space/punct boundaries).
def _compile_terms(terms: Iterable[str]) -> re.Pattern[str]:
    alts = []
    for t in sorted(set(terms), key=len, reverse=True):
        if t.isascii():
            alts.append(r"\b" + re.escape(t) + r"\b")
        else:
            alts.append(r"(?<![\w\u0900-\u0DFF])" + re.escape(t) + r"(?![\w\u0900-\u0DFF])")
    return re.compile("|".join(alts), re.I)


_OCC_PATTERNS: dict[str, re.Pattern[str]] = {
    canon: _compile_terms(OCCUPATION_LEXICON[canon]) for canon in _OCC_ORDER
}


def canonical_occupation(value: Optional[str]) -> Optional[str]:
    """Map an occupation/employment string to its canonical key, preserving distinctions."""
    if not value or not isinstance(value, str):
        return None
    raw = re.sub(r"\s+", " ", value).strip().casefold()
    # Remove trailing parenthetical hints like "Farmer (Cultivator)" only after checking full string
    candidates = [raw]
    base = re.sub(r"\s*\([^)]*\)\s*", " ", raw).strip()
    if base and base != raw:
        candidates.append(base)
    for text in candidates:
        for canon in _OCC_ORDER:
            if _OCC_PATTERNS[canon].search(text):
                return canon
    return None


def find_occupations_in_text(text: str) -> list[tuple[str, str, tuple[int, int]]]:
    """Return non-overlapping ``(canonical_key, matched_raw, (start, end))`` in text."""
    if not text:
        return []
    hits: list[tuple[str, str, tuple[int, int]]] = []
    used: list[tuple[int, int]] = []
    for canon in _OCC_ORDER:
        for m in _OCC_PATTERNS[canon].finditer(text):
            s, e = m.start(), m.end()
            if any(not (e <= us or s >= ue) for us, ue in used):
                continue
            used.append((s, e))
            hits.append((canon, m.group(0), (s, e)))
    hits.sort(key=lambda x: x[2][0])
    return hits


def occupation_matches(profile_occ: Optional[str], allowed_values: Iterable[str]) -> Optional[bool]:
    """Compare citizen occupation against allowed values using strict canonical equivalence.

    - ``agricultural_worker`` does NOT match ``farmer``.
    - ``government_employee`` does NOT silently match ``farmer`` or ``unemployed``.
    - ``registered_worker`` requires registration status separately; occupation alone does
      not satisfy a land-owning farmer rule.
    """
    if not profile_occ or is_unknown_value(profile_occ):
        return None
    p_canon = canonical_occupation(profile_occ)
    p_raw = re.sub(r"\s+", " ", str(profile_occ)).strip().casefold().split(" (")[0]
    for av in allowed_values:
        av_canon = canonical_occupation(str(av))
        av_raw = re.sub(r"\s+", " ", str(av)).strip().casefold().split(" (")[0]
        if p_canon and av_canon:
            if p_canon == av_canon:
                return True
            # Registered worker is a specialization of worker when matching generic "worker"
            if av_canon == "worker" and p_canon == "registered_worker":
                return True
            # Government employee is a specialization of employed when matching generic "employed"
            if av_canon == "employed" and p_canon == "government_employee":
                return True
        elif p_raw == av_raw:
            return True
    return False


# --------------------------------------------------------------------------- #
# Social Category, Gender, Marital Status
# --------------------------------------------------------------------------- #
SOCIAL_CATEGORY_LEXICON: dict[str, Tuple[str, ...]] = {
    "SC": ("sc", "scheduled caste", "scheduled castes", "अनुसूचित जाति"),
    "ST": ("st", "scheduled tribe", "scheduled tribes", "अनुसूचित जनजाति"),
    "OBC": ("obc", "other backward class", "other backward classes", "अन्य पिछड़ा वर्ग"),
    "EWS": ("ews", "economically weaker section", "economically weaker sections", "आर्थिक रूप से कमजोर"),
    "General": ("general", "unreserved", "सामान्य"),
}

_CAT_PATTERNS = {k: _compile_terms(v) for k, v in SOCIAL_CATEGORY_LEXICON.items()}


def canonical_category(value: Optional[str]) -> Optional[str]:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    for canon, pat in _CAT_PATTERNS.items():
        if pat.search(raw):
            return canon
    return None


def find_categories_in_text(text: str) -> list[tuple[str, str, tuple[int, int]]]:
    if not text:
        return []
    hits = []
    used: list[tuple[int, int]] = []
    for canon in ("SC", "ST", "OBC", "EWS", "General"):
        for m in _CAT_PATTERNS[canon].finditer(text):
            # Guard against "st" inside abbreviations like "1st"
            if m.group(0).casefold() == "st" and m.start() > 0 and text[m.start() - 1].isdigit():
                continue
            s, e = m.start(), m.end()
            if any(not (e <= us or s >= ue) for us, ue in used):
                continue
            used.append((s, e))
            hits.append((canon, m.group(0), (s, e)))
    hits.sort(key=lambda x: x[2][0])
    return hits


GENDER_LEXICON: dict[str, Tuple[str, ...]] = {
    "Female": ("female", "woman", "women", "girl", "girls", "mahila", "kanya", "महिला", "महिलाओं", "बालिका", "स्त्री", "মহিলা", "મહિલા", "பெண்"),
    "Male": ("male", "man", "men", "boy", "boys", "पुरुष", "পুরুষ", "પુરુષ", "ஆண்"),
    "Transgender": ("transgender", "third gender", "ट्रांसजेंडर"),
}
_GENDER_PATTERNS = {k: _compile_terms(v) for k, v in GENDER_LEXICON.items()}


def canonical_gender(value: Optional[str]) -> Optional[str]:
    if not value or not isinstance(value, str):
        return None
    for canon, pat in _GENDER_PATTERNS.items():
        if pat.search(value.strip()):
            return canon
    return None


MARITAL_LEXICON: dict[str, Tuple[str, ...]] = {
    "Widow": ("widow", "widows", "widowed", "विधवा"),
    "Divorced": ("divorced", "divorcee", "तलाकशुदा"),
    "Destitute": ("destitute", "abandoned woman", "abandoned women", "deserted woman", "निराश्रित"),
    "Married": ("married", "विवाहित"),
    "Unmarried": ("unmarried", "single", "अविवाहित"),
}
_MARITAL_PATTERNS = {k: _compile_terms(v) for k, v in MARITAL_LEXICON.items()}


def canonical_marital_status(value: Optional[str]) -> Optional[str]:
    if not value or not isinstance(value, str):
        return None
    for canon, pat in _MARITAL_PATTERNS.items():
        if pat.search(value.strip()):
            return canon
    return None


# --------------------------------------------------------------------------- #
# Income parsing (single amounts + Indian currency + ranges, never midpoint)
# --------------------------------------------------------------------------- #
_SINGLE_INCOME_RE = re.compile(
    r"^(?:₹|rs\.?|inr)?\s*(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>lakhs?|lacs?|l|crores?|cr)?$",
    re.I,
)
_RANGE_INCOME_RE = re.compile(
    r"^(?:between\s+)?(?:₹|rs\.?|inr)?\s*(?P<lo>\d[\d,]*(?:\.\d+)?)\s*(?P<lo_unit>lakhs?|lacs?|l|crores?|cr)?"
    r"\s*(?:-|–|—|to|and)\s*"
    r"(?:₹|rs\.?|inr)?\s*(?P<hi>\d[\d,]*(?:\.\d+)?)\s*(?P<hi_unit>lakhs?|lacs?|l|crores?|cr)?$",
    re.I,
)


def _valid_comma_number(num_str: str) -> bool:
    if "," not in num_str:
        return True
    return bool(
        re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", num_str)
        or re.fullmatch(r"\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?", num_str)
    )


def _parse_amount(num_str: str, unit: Optional[str]) -> Optional[float]:
    if not num_str:
        return None
    u = (unit or "").strip().lower()
    if u:
        if "," in num_str:
            return None  # Reject mixed formats like "1,25,000 Lakh"
        mult = 100000.0 if u in ("lakh", "lakhs", "lac", "lacs", "l") else (
            10000000.0 if u in ("crore", "crores", "cr") else 1.0
        )
    else:
        if not _valid_comma_number(num_str):
            return None
        mult = 1.0
    try:
        val = float(num_str.replace(",", "")) * mult
        return val if math.isfinite(val) and val >= 0 else None
    except ValueError:
        return None


@dataclass(frozen=True)
class ParsedIncome:
    kind: str               # "exact" | "range" | "invalid" | "missing"
    low: Optional[float] = None
    high: Optional[float] = None

    @property
    def exact_value(self) -> Optional[float]:
        return self.low if self.kind == "exact" else None


def parse_income_value(raw_value: Any) -> ParsedIncome:
    """Parse exact Indian income amounts OR ranges without ever taking a midpoint.

    - Zero income (0, "0", "₹0") is preserved as exact 0.0.
    - Booleans, negative numbers, and malformed groupings ("1,2,3", "1,25,000 Lakh") are invalid.
    - Ranges ("₹1,00,000 - ₹3,00,000", "1 to 2 lakh") return kind="range", low, high.
    """
    if raw_value is None:
        return ParsedIncome("missing")
    if isinstance(raw_value, bool):
        return ParsedIncome("invalid")
    if isinstance(raw_value, (int, float)):
        val = float(raw_value)
        if not math.isfinite(val) or val < 0:
            return ParsedIncome("invalid")
        return ParsedIncome("exact", low=val, high=val)
    raw = str(raw_value).strip()
    if not raw:
        return ParsedIncome("missing")
    cf = raw.casefold()
    if cf in _UNKNOWN_TOKENS or cf.startswith(("not sure", "unknown", "not provided")):
        return ParsedIncome("missing")

    m_single = _SINGLE_INCOME_RE.fullmatch(cf)
    if m_single:
        val = _parse_amount(m_single.group("num"), m_single.group("unit"))
        if val is None:
            return ParsedIncome("invalid")
        return ParsedIncome("exact", low=val, high=val)

    m_range = _RANGE_INCOME_RE.fullmatch(cf)
    if m_range:
        lo_u = m_range.group("lo_unit") or m_range.group("hi_unit")
        hi_u = m_range.group("hi_unit")
        lo = _parse_amount(m_range.group("lo"), lo_u)
        hi = _parse_amount(m_range.group("hi"), hi_u)
        if lo is None or hi is None or lo > hi:
            return ParsedIncome("invalid")
        if lo == hi:
            return ParsedIncome("exact", low=lo, high=hi)
        return ParsedIncome("range", low=lo, high=hi)

    return ParsedIncome("invalid")


def is_personal_income_field(field_name: Optional[str]) -> bool:
    """True when a criterion targets applicant personal/individual income rather than household/family income."""
    fn = (field_name or "").casefold()
    return bool(re.search(r"\b(?:personal|individual|own|applicant_income|self_income)\b|personal_|individual_|applicant_own", fn))


def is_household_income_field(field_name: Optional[str]) -> bool:
    """True when a criterion targets household/family income (including legacy `annual_income`)."""
    fn = (field_name or "").casefold()
    if is_personal_income_field(fn):
        return False
    return bool(re.search(r"\b(?:family|household)\b|annual_income|monthly_income|family_|household_", fn))
