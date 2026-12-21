"""Field-aware, deterministic semantic requirement model and bidirectional verifier.

Extends the source requirement parser into a shared, typed internal representation
(``Requirement``) used across official source parsing, semantic verification,
live evidence revalidation, and auto-publication.

The verifier never accepts a rule merely because a number, keyword, or description
text appears in a quotation. Every mandatory source requirement must be represented
structurally (A), and every extracted restriction must have faithful supporting
official evidence (B) — with matching field, subject, operator, value set, unit,
income period, polarity, and logical grouping.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field as dc_field
from typing import Any, Iterable, Optional, Tuple

import categories as cat
import indian_states as ist

# Re-export canonical 28 states + 8 UTs for backward compatibility
STATES = ist.STATES_AND_UTS

# --------------------------------------------------------------------------- #
# Numeric facts (backward-compatible Fact dataclass)
# --------------------------------------------------------------------------- #
_NUM = re.compile(r"(?<![\w.])(?:(?P<cur>rs\.?|inr|₹)\s*)?(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>lakhs?|lacs?|crores?)?", re.I)

_CUES = (
    ("upper_incl", r"not\s+(?:be\s+)?(?:more|greater|older|higher)\s+than|no\s+(?:more|greater|older)\s+than|(?:must|shall|should)?\s*not\s+exceed(?:ing)?|up\s*to|upto|at\s+most|maximum|max\.?|within|not\s+(?:be\s+)?(?:above|over)"),
    ("lower_incl", r"not\s+(?:be\s+)?(?:less|lower|younger)\s+than|no\s+(?:less|lower|younger)\s+than|at\s+least|minimum|min\.?|not\s+(?:be\s+)?(?:below|under)"),
    ("lower_excl", r"(?:more|greater|older|higher)\s+than|above|over|exceeding|beyond"),
    ("upper_excl", r"(?:less|lower|younger)\s+than|below|under|before"),
)
_CUE_RE = re.compile("|".join(f"(?P<{k}>{v})" for k, v in _CUES))
_CUR = r"(?:rs\.?|inr|₹)?"
_UNITS = r"(?:years?|yrs?|%|per\s*cent|percent|rupees?|rs\.?|hectares?|acres?|members?|persons?)?"
_SUFFIX_LOWER = re.compile(rf"^\s*{_UNITS}(?:\s+of\s+age|\s+old)?\s*(?:\+|(?:or|and)\s+(?:more|above|over|older|upwards?|plus)(?!\s*{_CUR}\s*\d))")
_SUFFIX_UPPER = re.compile(rf"^\s*{_UNITS}(?:\s+of\s+age|\s+old)?\s*(?:or|and)\s+(?:less|below|under|younger|lower)(?!\s*{_CUR}\s*\d)")
_RANGE_TO_AFTER = re.compile(rf"^\s*(?:years?|yrs?|%|lakhs?)?\s*(?:to|-|–|—)\s*{_CUR}\s*\d")
_RANGE_AND_AFTER = re.compile(rf"^\s*(?:years?|yrs?|%|lakhs?)?\s*and\s*{_CUR}\s*\d")
_BETWEEN_BEFORE = re.compile(rf"\bbetween\s*{_CUR}\s*$")
_RANGE_TO_BEFORE = re.compile(rf"\d(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?)?\s*(?:years?|yrs?|%)?\s*(?:to|-|–|—)\s*{_CUR}\s*$")
_RANGE_AND_BEFORE = re.compile(rf"\bbetween\s*{_CUR}\s*\d+(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?)?\s*(?:years?|yrs?|%)?\s*and\s*{_CUR}\s*$")

# 'or above' / 'and below' directly after a number belongs to that number, not to the next one
_OWNED_BY_PREVIOUS = re.compile(r"\d(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?)?\s*(?:years?|yrs?|%|per\s*cent|percent)?(?:\s+of\s+age|\s+old)?\s*(?:or|and)\s*$")
_OPTIONAL = re.compile(r"\b(?:may|preferably|preference|priority|desirable|encouraged)\b")
_EXCEPTION = re.compile(
    r"\b(?:relax(?:ed|able|ation)|(?:for|in\s+case\s+of)\s+(?:sc|st|obc|ews|women|woman|pwd|pwds|divyang|ex-?servicemen|"
    r"disabled|handicapped|widows?)\b[^.;]{0,40}\d|except(?:ion)?\s+for|provided\s+that|unless)\b"
)
_ELIGIBILITY_WORDS = re.compile(
    r"\b(?:eligible|eligibility|must|shall|should|only|applicants?|beneficiar\w+|candidates?|aged?|resident|criteria|qualif\w+|restricted\s+to|limited\s+to|open\s+(?:only\s+)?to|meant\s+for)\b"
)
_WITHDRAWN_RE = re.compile(
    r"\b(?:(?:has|have|is|are|was|were)\s+(?:been\s+)?(?:withdrawn|cancelled|canceled|rescinded|discontinued|abolished|terminated|superseded|suspended|repealed|revoked)|"
    r"no\s+longer\s+(?:applicable|in\s+(?:force|effect)|accepting\s+applications?|active|eligible|valid|open)|"
    r"(?:old|previous|former|earlier)\s+(?:eligibility\s+)?(?:criteria|rules?|guidelines?|conditions?)\s+(?:have|has|are|is)\s+(?:been\s+)?(?:withdrawn|replaced|superseded|cancelled|canceled|no\s+longer)|"
    r"scheme\s+(?:has\s+)?(?:closed\s+permanently|ended\s+permanently|withdrawn|superseded|discontinued))\b",
    re.I,
)

ELIGIBILITY_FIELDS = (
    "age", "income", "disability_pct", "household_size", "land_area",
    "experience_years", "residence_years", "marks_pct",
)
_EXEMPT = {"amount", "percent_benefit", "percent_other", "unknown", "date"}

_UNIT_BY_FIELD = {
    "age": "years",
    "income": "INR",
    "disability_pct": "%",
    "household_size": "members",
    "land_area": "hectares",
    "experience_years": "years",
    "residence_years": "years",
    "marks_pct": "%",
}


@dataclass(frozen=True)
class Fact:
    field: str
    side: Optional[str]          # "lower" | "upper" | None (no comparison wording)
    exclusive: bool
    value: float
    clause: str
    period: Optional[str] = None  # "monthly" | "annual" | None (income only)
    subject: Optional[str] = None  # "household" | "applicant" | None
    optional: bool = False
    exception: bool = False
    span: Tuple[int, int] = (0, 0)

    @property
    def key(self):
        return (self.field, self.side, self.exclusive, round(self.value, 2))


@dataclass(frozen=True)
class Requirement:
    """Shared typed semantic representation of one official eligibility requirement."""
    field: str
    subject: Optional[str] = None           # "applicant" | "household" | "family" | None
    operator: str = "require"               # "gte" | "gt" | "lte" | "lt" | "eq" | "in" | "not_in" | "exclude" | "require" | "withdrawn"
    value: Optional[Any] = None
    allowed_values: Tuple[str, ...] = ()
    excluded_values: Tuple[str, ...] = ()
    unit: Optional[str] = None
    period: Optional[str] = None            # "annual" | "monthly" | None
    exclusive: bool = False
    polarity: str = "positive"              # "positive" | "negative"
    mandatory: bool = True
    group_id: Optional[str] = None
    group_operator: str = "AND"             # "AND" | "OR"
    exceptions: Tuple[str, ...] = ()
    conditional: bool = False
    quote: str = ""
    location: Tuple[int, int] = (0, 0)
    method: str = "deterministic_parser_v3"
    uncertain: bool = False
    review_reason: Optional[str] = None


def _scaled(num: str, unit: Optional[str]) -> float:
    value = float(num)
    unit = (unit or "").lower()
    if unit.startswith(("lakh", "lac")):
        value *= 100000.0
    elif unit.startswith("crore"):
        value *= 10000000.0
    return round(value, 2)


def _clean(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", " ".join((text or "").split()).casefold())


def _last(pattern: str, text: str) -> Optional[int]:
    hits = [m.start() for m in re.finditer(pattern, text)]
    return hits[-1] if hits else None


def detect_withdrawal_or_superseding(text: str) -> Optional[str]:
    """Return matched withdrawal/cancellation/superseding statement, or None."""
    if not text:
        return None
    m = _WITHDRAWN_RE.search(" ".join(text.split()))
    return m.group(0) if m else None


def _field_of(clean: str, m: re.Match) -> tuple[str, Optional[str], Optional[str]]:
    """Return (field, income-period, subject) for a number occurrence from its *local* context."""
    after_full = clean[m.end():m.end() + 60]
    before_full = clean[max(0, m.start() - 75):m.start()]
    after = re.split(r"[.;]\s|:\s", after_full)[0]
    before = re.split(r"[.;]\s", before_full)[-1]
    period = None
    if re.search(r"\b(?:per\s+month|monthly|p\.?\s?m\b)|/\s*month", after[:40] + " " + before[-35:]):
        period = "monthly"
    elif re.search(r"\b(?:per\s+(?:annum|year)|annual(?:ly)?|yearly|p\.?\s?a\b)", after[:40] + " " + before[-45:]):
        period = "annual"
    # Income subject detection: household/family vs personal/individual/applicant's own
    local_subj_text = before[-55:] + " " + after[:35]
    subject = None
    if re.search(r"\b(?:family|household|combined\s+family|total\s+family|parents?'?\s+and\s+applicant)\b", local_subj_text):
        subject = "household"
    elif re.search(r"\b(?:personal|individual|applicant'?s?\s+own|own\s+income|self\s+income|his\s+or\s+her\s+own)\b", local_subj_text):
        subject = "applicant"

    unit = m.group("unit")
    cur = m.group("cur")
    if re.match(r"^\s*(?:%|per\s*cent|percent)", after):
        ctx = after[:50] + " " + before[-45:]
        if re.search(r"\b(?:disab\w*|divyang|impair\w*|handicap\w*|locomotor|blind\w*)\b", ctx):
            return "disability_pct", None, subject
        if re.search(r"\b(?:marks|aggregate|score|attendance|percentile|cgpa)\b", ctx):
            return "marks_pct", None, subject
        if re.search(r"\b(?:subsidy|grant|interest|rate|share|assistance|margin|loan|reservation|quota|seats?)\b", ctx):
            return "percent_benefit", None, subject
        return "percent_other", None, subject
    if re.match(r"^\s*(?:hectares?|ha\b|acres?|bigha|guntha|sq\.?\s*(?:m|ft|km))", after):
        return "land_area", None, subject
    if re.match(r"^\s*(?:persons?|members?)\b", after) or re.search(r"\b(?:family|household)\s+(?:size\s+)?(?:of|with|has|having|comprising)?\s*$", before):
        return "household_size", None, subject
    income_after = re.match(r"^\s*(?:per\s+(?:annum|year|month)\s+)?(?:annual\s+|monthly\s+)?(?:family\s+|household\s+|personal\s+|individual\s+)?(?:income|salary|earning)", after)
    income_before = _last(r"\b(?:income|salary|earnings?|earning)\b", before)
    nearer_age = income_before is not None and _last(r"\b(?:aged?|old)\b", before) is not None and _last(r"\b(?:aged?|old)\b", before) > income_before
    if income_after or (
        income_before is not None and len(before) - income_before <= 65 and not nearer_age
        and not re.search(r"\d", before[income_before:])
        and (cur or unit or re.search(r"(?:rs\.?|₹|inr|rupees?)", before[income_before:]))
    ):
        return "income", period, subject
    if re.match(r"^\s*(?:years?|yrs?)\b", after) or re.search(r"\b(?:age|aged|old)\s*(?:of|is|between|:)?\s*$", before):
        tail = after[:60]
        if re.match(r"^\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|service|standing|in\s+(?:operation|business|existence)|working)", tail):
            return "experience_years", None, subject
        if re.match(r"^\s*(?:years?|yrs?)\s*(?:of\s+)?(?:residen\w*|domicile)|^\s*(?:years?|yrs?)\s+in\s+(?:the\s+)?state|^\s*(?:years?|yrs?)\s+continuous", tail):
            return "residence_years", None, subject
        if re.match(r"^\s*(?:years?|yrs?)\s*(?:of\s+age|old)", tail):
            return "age", None, subject
        families = {
            "age": _last(r"\b(?:age|aged|old|birth)\b", before),
            "residence_years": _last(r"\b(?:resid\w*|domicile|living|staying|lived)\b", before),
            "experience_years": _last(r"\b(?:experience|service|standing|operating|registered|working)\b", before),
        }
        families = {k: v for k, v in families.items() if v is not None}
        if families:
            return max(families, key=families.get), None, subject
        return "age", None, subject
    if cur or unit or re.search(r"\b(?:rupees?|rs\.?)\b", after[:12]):
        return "amount", period, subject
    if 1900 <= float(m.group("num")) <= 2100 and not unit:
        return "date", None, subject
    return "unknown", period, subject


def _side(clean: str, m: re.Match) -> tuple[Optional[str], bool]:
    before, after = clean[max(0, m.start() - 45):m.start()], clean[m.end():m.end() + 40]
    side, excl = None, False
    if _RANGE_TO_AFTER.match(after) or (_BETWEEN_BEFORE.search(before) and _RANGE_AND_AFTER.match(after)):
        return "lower", False
    if _RANGE_TO_BEFORE.search(before) or _RANGE_AND_BEFORE.search(before):
        return "upper", False
    cues = [
        c for c in _CUE_RE.finditer(before)
        if not re.search(r"\d", before[c.end():]) and len(before) - c.end() <= 22
        and not (_OWNED_BY_PREVIOUS.search(before[:c.start()]) and re.search(r"\b(?:and|or|but)\b", before[c.end():]))
    ]
    if cues:
        kind = cues[-1].lastgroup
        side, excl = kind.split("_")[0], kind.endswith("excl")
    if side is None:
        if _SUFFIX_LOWER.match(after):
            side = "lower"
        elif _SUFFIX_UPPER.match(after):
            side = "upper"
    return side, excl


def parse_numeric_facts(text: str) -> list[Fact]:
    """Every number in the text with its field, comparison side, inclusiveness, subject, period, and clause."""
    clean = _clean(text)
    raw: list[tuple[re.Match, str, Optional[str], Optional[str]]] = []
    for m in _NUM.finditer(clean):
        seg_start = max(clean.rfind(". ", 0, m.start()), clean.rfind("; ", 0, m.start()), -1) + 1
        if re.match(r"^\s*\(?\d+[.)]\s", clean[seg_start:m.end() + 2]) and m.start() - seg_start <= 4:
            continue
        field, period, subject = _field_of(clean, m)
        raw.append((m, field, period, subject))
    facts: list[Fact] = []
    facts_prev = None
    for i, (m, field, period, subject) in enumerate(raw):
        if field == "unknown":
            nxt = raw[i + 1] if i + 1 < len(raw) else None
            if (
                nxt and nxt[1] != "unknown" and clean[m.end():nxt[0].start()].strip()
                and len(clean[m.end():nxt[0].start()]) <= 28
                and not re.search(r"[.;:]", clean[m.end():nxt[0].start()])
                and re.fullmatch(
                    r"\s*(?:years?|yrs?)?\s*(?:but|and|to|or|-|–|—)?\s*(?:not\s+)?(?:[a-z]+\s+){0,3}(?:rs\.?|inr|₹)?\s*",
                    clean[m.end():nxt[0].start()],
                )
            ):
                field, period, subject = nxt[1], nxt[2], nxt[3]
        if field in ("amount", "unknown") and facts_prev is not None and facts_prev[0] in ELIGIBILITY_FIELDS:
            gap = clean[facts_prev[3].end():m.start()]
            if re.fullmatch(r"\s*(?:years?|yrs?|%|lakhs?|lacs?)?\s*(?:to|-|–|—|and)\s*", gap):
                field, period, subject = facts_prev[0], facts_prev[1], facts_prev[2]
        facts_prev = (field, period, subject, m)
        side, excl = _side(clean, m)
        s0 = max(clean.rfind(". ", 0, m.start()), clean.rfind("; ", 0, m.start()), -1) + 1
        e0 = clean.find(". ", m.end())
        clause = clean[s0:e0 if e0 != -1 else len(clean)].strip()
        facts.append(
            Fact(
                field, side, excl, _scaled(m.group("num"), m.group("unit")), clause, period, subject,
                bool(_OPTIONAL.search(clause)), bool(_EXCEPTION.search(clause)), (m.start(), m.end()),
            )
        )
    return facts


# --------------------------------------------------------------------------- #
# Mapping extracted rules onto the same canonical vocabulary
# --------------------------------------------------------------------------- #
_NAME_FIELDS = (
    ("disability_pct", r"disab|pwd|divyang"),
    ("income", r"income|salary|earning"),
    ("household_size", r"household[_\s]*size|family[_\s]*size|members|household_members"),
    ("land_area", r"land|hectare|acre|holding|bigha"),
    ("experience_years", r"experience|years_of_service|business_age|years_in_operation"),
    ("residence_years", r"residence_(?:years|duration)|years_(?:of_)?residen|domicile_years|years_in_state"),
    ("marks_pct", r"marks|aggregate|attendance|cgpa|score"),
    ("age", r"^age$|^dob$|date_of_birth|^age_"),
)


def criterion_field(c) -> Optional[str]:
    """The numeric field a criterion bounds, from its type and *field name* (never its description)."""
    ctype, name = c.condition_type.value, (c.field_name or "").casefold()
    by_name = next((f for f, pat in _NAME_FIELDS if re.search(pat, name)), None)
    by_type = {"age": "age", "income": "income", "disability": "disability_pct"}.get(ctype)
    if by_type and by_name and by_name != by_type and not (by_type == "age" and by_name == "age"):
        return by_name
    return by_type or by_name


def criterion_income_subject(c) -> str:
    """Subject implied by a criterion's field_name: 'applicant' (personal) vs 'household' (default)."""
    fn = (c.field_name or "").casefold()
    if cat.is_personal_income_field(fn):
        return "applicant"
    return "household"


def criterion_income_period(c) -> str:
    """Period implied by a criterion's field_name: 'monthly' vs 'annual' (default)."""
    fn = (c.field_name or "").casefold()
    if "month" in fn:
        return "monthly"
    return "annual"


def structural_text(c) -> str:
    """Everything a criterion *structurally* says. Deliberately excludes description and question."""
    parts = [c.condition_type.value, c.field_name or ""]
    parts += [str(v) for v in (c.allowed_values or [])] + [str(v) for v in (c.excluded_values or [])]
    if c.exact_value is not None:
        parts.append(str(c.exact_value))
    return " ".join(parts).casefold().replace("_", " ")


def criteria_with_paths(group, path=()):
    """Yield (criterion, ancestor groups) so grouping can be checked."""
    for c in group.conditions:
        yield c, path + (group,)
    for g in getattr(group, "subgroups", []) or []:
        yield from criteria_with_paths(g, path + (group,))


def _loosened(path) -> bool:
    """True when the criterion sits in an OR group with alternatives, i.e. it is not individually mandatory."""
    for g in path:
        if g.operator.value == "OR" and len(g.conditions) + len(getattr(g, "subgroups", []) or []) > 1:
            return True
    return False


def _shared_or_group(path_a, path_b) -> bool:
    """True when both criteria share an enclosing OR group (direct or nested branches)."""
    ids_a = {id(g): g for g in path_a if g.operator.value == "OR" and len(g.conditions) + len(getattr(g, "subgroups", []) or []) > 1}
    for g in path_b:
        if id(g) in ids_a:
            return True
    return False


def _bound_matches(c, f: Fact) -> bool:
    lo, hi = c.min_value, c.max_value
    if f.side == "lower" or (f.side is None and f.field == "disability_pct"):
        return lo is not None and abs(float(lo) - f.value) < 0.01 and bool(c.min_exclusive) == f.exclusive
    if f.side == "upper":
        return hi is not None and abs(float(hi) - f.value) < 0.01 and bool(c.max_exclusive) == f.exclusive
    return False


# --------------------------------------------------------------------------- #
# Checking one rule bound against its quotation (field, period, AND subject aware)
# --------------------------------------------------------------------------- #
def check_income_subject(quote: str, field_name: Optional[str], stated_facts: Optional[list[Fact]] = None) -> Optional[str]:
    """Reject family/household income vs personal income mismatch."""
    crit_subj = "applicant" if cat.is_personal_income_field(field_name) else "household"
    facts = [f for f in (stated_facts if stated_facts is not None else parse_numeric_facts(quote)) if f.field == "income"]
    subjects = {f.subject for f in facts if f.subject is not None}
    if not subjects:
        qf = (quote or "").casefold()
        if re.search(r"\b(?:family|household)\s+(?:annual\s+|monthly\s+)?income\b|\bincome\s+of\s+(?:the\s+)?(?:family|household)\b", qf):
            subjects.add("household")
        if re.search(r"\b(?:personal|individual|applicant'?s?\s+own|own)\s+(?:annual\s+|monthly\s+)?income\b", qf):
            subjects.add("applicant")
    if crit_subj == "applicant" and subjects == {"household"}:
        return "subject_mismatch: source states family/household income, not personal/individual income"
    if crit_subj == "household" and subjects == {"applicant"}:
        return "subject_mismatch: source states personal/individual income, not household/family income"
    return None


def check_bound(
    quote: str,
    field: str,
    value: float,
    *,
    lower: bool,
    exclusive: bool,
    label: str,
    criterion_is_annual: bool = True,
    field_name: Optional[str] = None,
) -> Optional[str]:
    """None when the quotation states this exact bound for this field; otherwise why not."""
    facts = parse_numeric_facts(quote)
    same_value = [f for f in facts if abs(f.value - value) < 0.01]
    if not same_value:
        return f"{label} {value:g} not grounded in quotation"
    mine = [f for f in same_value if f.field == field]
    if not mine:
        others = sorted({f.field for f in same_value})
        return f"{label} {value:g} belongs to {', '.join(others)} in the quotation, not to {field}"
    want = "lower" if lower else "upper"
    opposite = "upper" if lower else "lower"
    if any(f.side == opposite for f in mine):
        return f"{label} {value:g} is stated with the opposite comparison direction (or conflicting wording)"
    stated = [f for f in mine if f.side == want]
    if not stated and field == "disability_pct" and lower and any(f.side is None for f in mine):
        stated = [f for f in mine if f.side is None]
    if not stated:
        return f"{label} {value:g} has no comparison wording for {field} in the quotation"
    if not any(f.exclusive == exclusive for f in stated):
        return (
            f"{label} {value:g} requires {'exclusive' if exclusive else 'inclusive'} {want} bound; "
            f"quotation states the {'inclusive' if exclusive else 'exclusive'} one"
        )
    if field == "income":
        if any(f.period == "monthly" for f in stated) and criterion_is_annual:
            return "Monthly income threshold cannot ground an annual income limit"
        if any(f.period == "annual" for f in stated) and not criterion_is_annual:
            return "Annual income threshold cannot ground a monthly income limit"
        if field_name is not None:
            subj_err = check_income_subject(quote, field_name, stated)
            if subj_err:
                return subj_err
    return None


# --------------------------------------------------------------------------- #
# Polarity / negation verification
# --------------------------------------------------------------------------- #
def verify_exclusion_polarity(criterion, label: str = "exclusion") -> Optional[str]:
    """Validate that an exclusion rule actually excludes affirmative answers and does NOT invert polarity.

    For example, 'Persons owning a four-wheeler are not eligible':
      - excluded_values=['Yes']  -> OK
      - allowed_values=['No']    -> OK
      - exact_value=False / 'No' -> OK
      - excluded_values=['No']   -> REJECTED (reversed polarity!)
      - allowed_values=['Yes']   -> REJECTED (reversed polarity!)
      - exact_value=True / 'Yes' -> REJECTED (reversed polarity!)
      - no structural constraint -> REJECTED (description alone is insufficient!)
    """
    allowed = criterion.allowed_values or []
    excluded = criterion.excluded_values or []
    exact = criterion.exact_value

    if not allowed and not excluded and exact is None:
        return f"polarity_mismatch: '{label}' exclusion has no structural excluded_values/allowed_values/exact_value"

    if excluded:
        norm_excl = [cat.normalize_bool_answer(v) for v in excluded]
        # Reject if ANY excluded value is explicitly False/No
        if any(b is False for b in norm_excl):
            return f"polarity_mismatch: '{label}' exclusion incorrectly excludes 'No'/False"
        # Reject if it does not exclude affirmative True/Yes
        if all(b is not True for b in norm_excl):
            # Allow domain-specific string exclusions only if not boolean-inverted
            if not any(str(v).strip().casefold() in ("yes", "true", "1", "owner", "owns", "payer", "employed") for v in excluded):
                return f"polarity_mismatch: '{label}' exclusion does not exclude affirmative status (got {excluded})"

    if allowed:
        norm_allow = [cat.normalize_bool_answer(v) for v in allowed]
        if any(b is True for b in norm_allow):
            return f"polarity_mismatch: '{label}' exclusion incorrectly allows 'Yes'/True"
        if all(b is not False for b in norm_allow):
            return f"polarity_mismatch: '{label}' exclusion allows unexpected affirmative/ambiguous values {allowed}"

    if exact is not None:
        eb = cat.normalize_bool_answer(exact)
        if eb is True:
            return f"polarity_mismatch: '{label}' exclusion incorrectly requires exact_value=True/'Yes'"
        if eb is None:
            return f"polarity_mismatch: '{label}' exclusion has ambiguous exact_value={exact!r}"

    return None


# --------------------------------------------------------------------------- #
# Patterns for requirements, exclusions, and eligibility context
# --------------------------------------------------------------------------- #
_NEG = r"(?:not\s+eligible|ineligible|not\s+(?:be\s+)?(?:entitled|permitted|allowed|covered)|excluded?|shall\s+not|must\s+not|cannot|should\s+not|no\s+member|bar(?:red)?\s+from|disqualif\w+)"
_VEHICLE = re.compile(
    r"\b(?:own(?:s|ing|ed)?|possess(?:es|ing)?|having|has|have|with|registered)\b[^.;]{0,30}\b(?:four[-\s]?wheel\w*|two[-\s]?wheel\w*|three[-\s]?wheel\w*|motor\s*(?:vehicle|cycle|car)s?|"
    r"cars?|jeep|tractors?|vehicles?|bike|scooter)\b|\b(?:four[-\s]?wheel\w*|two[-\s]?wheel\w*|three[-\s]?wheel\w*|vehicle|car|tractor)\s+owners?\b",
    re.I,
)
_STRUCT_VEHICLE = re.compile(r"vehicle|wheeler|\bcar\b|motor|tractor|bike|scooter", re.I)
_TAX = re.compile(r"\bincome[-\s]*tax\s*(?:pay(?:er|ee)s?|assessees?|return)\b|\b(?:pay|paying|assessed\s+to)\s+income[-\s]*tax\b", re.I)
_GOVT = re.compile(r"\b(?:government|govt\.?|public\s+sector)\s+(?:employees?|servants?|staff|service)\b", re.I)
_INST_LAND = re.compile(r"\binstitutional\s+land\s*holders?\b", re.I)
_EXISTING_BEN = re.compile(
    r"\b(?:already\s+(?:availing|receiving|enrolled|beneficiary)|receiving\s+(?:any\s+)?other\s+(?:pension|scholarship|benefit)|not\s+receiving\s+(?:any\s+)?(?:other\s+)?pension|existing\s+beneficiar\w+)\b",
    re.I,
)
_CREAMY = re.compile(r"\b(?:non[-\s]*creamy\s+layer|creamy\s+layer)\b", re.I)
_CONST_POST = re.compile(r"\bconstitutional\s+posts?\b", re.I)
_DISABLED = re.compile(
    r"\b(?:person|persons|people|applicants?)\s+with\s+(?:\d+\s*%\s*)?(?:disabilit\w+|benchmark)|\b(?:divyang\w*|disabled|physically\s+handicapped|differently\s+abled)\b",
    re.I,
)
_CITIZEN = re.compile(r"\b(?:indian\s+citizens?|citizens?\s+of\s+india|must\s+be\s+an?\s+indian)\b", re.I)
_REGISTRATION = re.compile(
    r"\b(?:registered\s+(?:with|under|on)\s+(?:the\s+)?(?:bocw|e-?shram|labour\s+board|labor\s+board|employment\s+exchange|udyam|state\s+board)|"
    r"registered\s+(?:construction|unorgani[sz]ed)\s+workers?|holding\s+(?:a\s+)?valid\s+(?:registration|shramik|bocw|labour\s+card))\b",
    re.I,
)
_MINORITY = re.compile(r"\b(?:minority\s+(?:communit\w+|students?|applicants?|groups?)|belong\w*\s+to\s+(?:a\s+)?(?:notified\s+|recognized\s+)?minority)\b", re.I)
_DOC_LIST_LINE = re.compile(r"^\s*(?:required\s+documents?|documents?\s+required|supporting\s+documents?|list\s+of\s+documents?|enclosures?|attach(?:ments?)?)[\s:*\-]", re.I)
_HOUSEHOLD_SUBJ = re.compile(r"\b(?:any\s+(?:member|family\s+member|household\s+member)|family\s+members?|household\s+members?|in\s+the\s+(?:family|household)|immediate\s+family)\b", re.I)

COMPARISON_NEGATION = re.compile(
    r"\b(?:must|shall|should|cannot|can\s*not|may)\s+not\s+(?:be\s+)?(?:exceed\w*|more|less|greater|lower|higher|below|above|under|over|younger|older)\b|"
    r"\bnot\s+(?:be\s+)?(?:more|less|greater|lower|higher|older|younger)\s+than\b|\bnot\s+exceed\w*"
)


def strip_comparison_negation(text: str) -> str:
    """'must not exceed 40' is a bound, not an exclusion clause."""
    return COMPARISON_NEGATION.sub(" ", text)


def _segments_with_spans(text: str) -> list[tuple[str, str, int, int]]:
    """Return list of (original_segment, clean_segment, start, end)."""
    norm = " ".join((text or "").split())
    out: list[tuple[str, str, int, int]] = []
    pos = 0
    for part in re.split(r"(?<=[.;!?])\s+|\n+", norm):
        p = part.strip()
        if not p:
            continue
        idx = norm.find(p, pos)
        start = idx if idx != -1 else pos
        end = start + len(p)
        pos = end
        out.append((p, _clean(p), start, end))
    return out


def _segments(text: str) -> list[str]:
    return [c for _, c, _, _ in _segments_with_spans(text)]


def _is_or_clause_between(seg_clean: str, pos_a: int, pos_b: int) -> bool:
    """True if 'or' connects clauses at pos_a and pos_b without an overriding 'and'."""
    lo, hi = (pos_a, pos_b) if pos_a <= pos_b else (pos_b, pos_a)
    between = seg_clean[lo:hi]
    between = re.sub(r"\band\s+(?:above|below|over|under|older|younger|more|less)\b", "", between)
    between = re.sub(r"\bor\s+(?:above|below|over|under|older|younger|more|less|more\s+than)\b", "", between)
    return bool(re.search(r"\bor\b", between)) and not bool(re.search(r"\band\b", between))


# --------------------------------------------------------------------------- #
# Full source text -> list[Requirement] parser
# --------------------------------------------------------------------------- #
def parse_requirements(source_text: str) -> list[Requirement]:
    """Parse official eligibility prose into typed ``Requirement`` objects."""
    if not source_text or not source_text.strip():
        return []
    reqs: list[Requirement] = []
    withdrawn = detect_withdrawal_or_superseding(source_text)
    if withdrawn:
        reqs.append(
            Requirement(
                field="withdrawn",
                operator="withdrawn",
                polarity="negative",
                mandatory=True,
                quote=withdrawn,
                uncertain=True,
                review_reason=f"Official source states scheme/criteria withdrawn or superseded: '{withdrawn}'",
            )
        )
        return reqs

    group_seq = 0
    for orig_seg, seg, s_start, s_end in _segments_with_spans(source_text):
        # Never infer mandatory eligibility restrictions solely from document lists
        if _DOC_LIST_LINE.match(orig_seg):
            continue
        is_optional = bool(_OPTIONAL.search(seg))
        is_exc = bool(_EXCEPTION.search(seg))
        exc_tuple = (orig_seg[:140],) if is_exc else ()
        is_excl_clause = bool(re.search(_NEG, strip_comparison_negation(seg)))
        has_elig_ctx = bool(_ELIGIBILITY_WORDS.search(seg)) or is_excl_clause

        # 1. Numeric facts within this segment (detect intra-segment OR alternatives!)
        sf = [f for f in parse_numeric_facts(seg) if f.field in ELIGIBILITY_FIELDS]
        or_fact_indices: dict[int, str] = {}
        for idx in range(len(sf) - 1):
            a, b = sf[idx], sf[idx + 1]
            if a.field != b.field and a.side and b.side and _is_or_clause_between(seg, a.span[1], b.span[0]):
                gid = or_fact_indices.get(idx)
                if not gid:
                    group_seq += 1
                    gid = f"or_grp_{group_seq}"
                    or_fact_indices[idx] = gid
                or_fact_indices[idx + 1] = gid
            elif a.field != b.field and a.field == "age" and b.field == "disability_pct" and _is_or_clause_between(seg, a.span[1], b.span[0]):
                group_seq += 1
                gid = f"or_grp_{group_seq}"
                or_fact_indices[idx] = gid
                or_fact_indices[idx + 1] = gid

        for idx, f in enumerate(sf):
            gid = or_fact_indices.get(idx)
            op = (
                "gt" if f.side == "lower" and f.exclusive else
                "gte" if f.side == "lower" else
                "lt" if f.side == "upper" and f.exclusive else
                "lte" if f.side == "upper" else
                "gte" if f.field == "disability_pct" else
                "unknown"
            )
            reqs.append(
                Requirement(
                    field=f.field,
                    subject=f.subject,
                    operator=op,
                    value=f.value,
                    unit=_UNIT_BY_FIELD.get(f.field),
                    period=f.period,
                    exclusive=f.exclusive,
                    polarity="positive",
                    mandatory=not (is_optional or f.optional),
                    group_id=gid,
                    group_operator="OR" if gid else "AND",
                    exceptions=exc_tuple,
                    conditional=is_exc,
                    quote=orig_seg,
                    location=(s_start, s_end),
                    uncertain=(op == "unknown" and has_elig_ctx) or is_exc,
                    review_reason=(
                        "relaxation/exception present" if is_exc
                        else ("missing comparison operator" if op == "unknown" and has_elig_ctx else None)
                    ),
                )
            )

        # 2. State residence mentions (case-sensitive abbreviations + full/historical/multilingual names)
        if not ist.is_all_india_text(orig_seg):
            state_mentions = ist.find_state_mentions_in_text(orig_seg, require_residence_context=True)
            pos_states = tuple(dict.fromkeys(m.state for m in state_mentions if not m.negated))
            neg_states = tuple(dict.fromkeys(m.state for m in state_mentions if m.negated))
            if pos_states:
                reqs.append(
                    Requirement(
                        field="state",
                        subject="applicant",
                        operator="in",
                        allowed_values=pos_states,
                        polarity="positive",
                        mandatory=not is_optional,
                        exceptions=exc_tuple,
                        quote=orig_seg,
                        location=(s_start, s_end),
                    )
                )
            if neg_states:
                reqs.append(
                    Requirement(
                        field="state",
                        subject="applicant",
                        operator="not_in",
                        excluded_values=neg_states,
                        polarity="negative",
                        mandatory=not is_optional,
                        exceptions=exc_tuple,
                        quote=orig_seg,
                        location=(s_start, s_end),
                    )
                )

        # 3. Exclusions (negative polarity) with subject detection (applicant vs household/family)
        if is_excl_clause:
            excl_subj = "household" if _HOUSEHOLD_SUBJ.search(seg) else "applicant"
            for label, pat in (
                ("vehicle_ownership", _VEHICLE),
                ("income_tax_payer", _TAX),
                ("government_employee", _GOVT),
                ("institutional_landholder", _INST_LAND),
                ("existing_beneficiary", _EXISTING_BEN),
                ("creamy_layer", _CREAMY),
                ("constitutional_post", _CONST_POST),
            ):
                if pat.search(orig_seg):
                    reqs.append(
                        Requirement(
                            field=label,
                            subject=excl_subj,
                            operator="exclude",
                            excluded_values=("Yes",),
                            polarity="negative",
                            mandatory=True,
                            exceptions=exc_tuple,
                            quote=orig_seg,
                            location=(s_start, s_end),
                        )
                    )

        # 4. Occupation / employment requirements (ONLY in eligibility context, NOT bare titles!)
        if has_elig_ctx:
            occ_hits = cat.find_occupations_in_text(orig_seg)
            # Exclude government_employee when it's part of an exclusion clause (already captured above)
            filtered_occs = []
            for canon, raw_occ, span in occ_hits:
                if canon == "government_employee" and is_excl_clause:
                    continue
                if canon == "senior_citizen":
                    continue  # senior citizen is usually paired with age 60+
                # Skip if this specific occupation mention is directly negated in a non-eligibility-word context
                pre_local = orig_seg[max(0, span[0] - 25):span[0]].casefold()
                if is_excl_clause and not re.search(r"\b(?:only|must\s+be|applicants?\s+must)\b", orig_seg[:span[0]], re.I):
                    # Check if this whole sentence is an exclusion of that occupation (e.g. "Government employees are not eligible")
                    if not re.search(r"\bunemployed\b", raw_occ, re.I):
                        continue
                # Ensure "employed" isn't falsely triggered by "not employed"
                if canon == "employed" and re.search(r"\bnot\s+$", pre_local):
                    continue
                filtered_occs.append((canon, raw_occ, span))

            # Explicit "must be unemployed" / "only farmers are eligible" / "only students are eligible"
            if filtered_occs:
                # Group occupations coordinated by 'or' / '/' / ',' within the same clause
                occ_set = tuple(dict.fromkeys(c for c, _, _ in filtered_occs))
                # Determine if occupation statement is mandatory/restrictive
                is_restrictive = bool(
                    re.search(
                        r"\b(?:only|exclusively|must\s+be|shall\s+be|should\s+be|meant\s+for|restricted\s+to|limited\s+to|open\s+(?:only\s+)?to|applicants?\s+(?:must|should|shall)\s+be|eligible\s+(?:only\s+)?for)\b",
                        seg,
                    )
                ) or bool(re.search(r"\bare\s+eligible\b", seg))
                if is_restrictive and not is_optional:
                    reqs.append(
                        Requirement(
                            field="occupation",
                            subject="applicant",
                            operator="in",
                            allowed_values=occ_set,
                            polarity="positive",
                            mandatory=True,
                            exceptions=exc_tuple,
                            quote=orig_seg,
                            location=(s_start, s_end),
                        )
                    )

        # 5. Registration requirement (separate from occupation!)
        if _REGISTRATION.search(orig_seg) and has_elig_ctx:
            reqs.append(
                Requirement(
                    field="registration",
                    subject="applicant",
                    operator="require",
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )

        # 6. Social category (SC/ST/OBC/EWS)
        if has_elig_ctx and re.search(r"\b(?:only|exclusively|meant\s+for|belong\w*\s+to|applicants?\s+(?:from|of|belonging)|restricted\s+to|category|categories|scheduled\s+(?:caste|tribe)|backward\s+class|economically\s+weaker)\b", seg):
            if not _EXCEPTION.search(seg):
                cats = tuple(dict.fromkeys(c for c, _, _ in cat.find_categories_in_text(orig_seg) if c != "General"))
                if cats:
                    reqs.append(
                        Requirement(
                            field="category",
                            subject="applicant",
                            operator="in",
                            allowed_values=cats,
                            polarity="positive",
                            mandatory=not is_optional,
                            quote=orig_seg,
                            location=(s_start, s_end),
                        )
                    )

        # 7. Gender restriction
        if has_elig_ctx and not re.search(r"\b(?:men\s+and\s+women|both\s+male\s+and\s+female|all\s+genders?)\b", seg):
            if re.search(r"\b(?:(?:exclusively|only|meant)\s+for\s+(?:women|woman|female|girl|girls)|(?:female|women|woman|girl)\s+(?:applicants?|students?|candidates?)\s+only|must\s+be\s+a?\s*(?:woman|female|girl))\b", seg):
                reqs.append(
                    Requirement(
                        field="gender",
                        subject="applicant",
                        operator="in",
                        allowed_values=("Female",),
                        polarity="positive",
                        mandatory=not is_optional,
                        quote=orig_seg,
                        location=(s_start, s_end),
                    )
                )

        # 8. Marital status
        if re.search(r"\b(?:widows?|divorced|destitute|abandoned\s+women)\b", seg) and has_elig_ctx:
            mstat = cat.canonical_marital_status(orig_seg)
            reqs.append(
                Requirement(
                    field="marital_status",
                    subject="applicant",
                    operator="in",
                    allowed_values=(mstat,) if mstat else ("Widow",),
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )

        # 9. Disability without numeric percentage already emitted
        if _DISABLED.search(seg) and has_elig_ctx and not any(f.field == "disability_pct" for f in sf):
            reqs.append(
                Requirement(
                    field="disability_pct",
                    subject="applicant",
                    operator="require",
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )

        # 10. Citizenship
        if _CITIZEN.search(seg) and has_elig_ctx:
            reqs.append(
                Requirement(
                    field="citizenship",
                    subject="applicant",
                    operator="eq",
                    value="Indian",
                    allowed_values=("Indian",),
                    polarity="positive",
                    mandatory=False,  # Platform default assumes Indian residents unless explicitly disputed
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )

        # 11. Minority status
        if _MINORITY.search(seg) and has_elig_ctx:
            reqs.append(
                Requirement(
                    field="minority_status",
                    subject="applicant",
                    operator="require",
                    allowed_values=("Yes",),
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )

        # 12. BPL / Rural-Urban area type
        if re.search(r"\b(?:bpl\s+(?:card|family|household|list)|below\s+poverty\s+line|antyodaya)\b", seg) and has_elig_ctx:
            reqs.append(
                Requirement(
                    field="bpl",
                    subject="household",
                    operator="require",
                    allowed_values=("Yes",),
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )
        if re.search(r"\b(?:rural\s+areas?\s+only|only\s+for\s+rural)\b", seg):
            reqs.append(
                Requirement(
                    field="area_type",
                    subject="household",
                    operator="in",
                    allowed_values=("rural",),
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )
        elif re.search(r"\b(?:urban\s+areas?\s+only|only\s+for\s+urban)\b", seg):
            reqs.append(
                Requirement(
                    field="area_type",
                    subject="household",
                    operator="in",
                    allowed_values=("urban",),
                    polarity="positive",
                    mandatory=not is_optional,
                    quote=orig_seg,
                    location=(s_start, s_end),
                )
            )

    return reqs


# --------------------------------------------------------------------------- #
# Matching helpers for bidirectional verification
# --------------------------------------------------------------------------- #
def _criterion_matches_exclusion(c, label: str) -> tuple[bool, Optional[str]]:
    """Check if criterion structurally implements `label` exclusion AND has valid polarity."""
    st = structural_text(c)
    field_hit = False
    if label == "vehicle_ownership":
        field_hit = bool(_STRUCT_VEHICLE.search(st))
    elif label == "income_tax_payer":
        field_hit = "tax" in st
    elif label == "government_employee":
        field_hit = bool(re.search(r"\b(?:govt|government|public sector|civil servant)\b", st))
    elif label == "institutional_landholder":
        field_hit = "institutional" in st and "land" in st
    elif label == "existing_beneficiary":
        field_hit = any(k in st for k in ("already", "existing", "other pension", "other scholarship", "one account", "beneficiary"))
    elif label == "creamy_layer":
        field_hit = any(k in st for k in ("creamy", "ncl"))
    elif label == "constitutional_post":
        field_hit = any(k in st for k in ("constitutional", "mla", "minister"))
    if not field_hit:
        return False, None
    pol_err = verify_exclusion_polarity(c, label)
    if pol_err:
        return False, pol_err
    return True, None


def _criterion_matches_req(c, req: Requirement) -> bool:
    """Return True iff criterion `c` structurally implements requirement `req`."""
    ctype = c.condition_type.value
    st = structural_text(c)

    if req.field in ELIGIBILITY_FIELDS:
        cf = criterion_field(c)
        if cf != req.field:
            return False
        if req.field == "disability_pct" and req.value is None:
            return True
        if req.value is None:
            return False
        if req.operator in ("gte", "gt"):
            return c.min_value is not None and abs(float(c.min_value) - float(req.value)) < 0.01 and bool(c.min_exclusive) == req.exclusive
        if req.operator in ("lte", "lt"):
            return c.max_value is not None and abs(float(c.max_value) - float(req.value)) < 0.01 and bool(c.max_exclusive) == req.exclusive
        return False

    if req.field == "state":
        if ctype != "state":
            return False
        if req.polarity == "negative":
            excl_states = {ist.canonical_state(v) for v in (c.excluded_values or [])}
            return all(s in excl_states for s in req.excluded_values)
        allowed_states = {ist.canonical_state(v) for v in (c.allowed_values or [])}
        return all(s in allowed_states for s in req.allowed_values)

    if req.field == "occupation":
        if ctype != "occupation" and "occupation" not in (c.field_name or "").casefold() and "employ" not in (c.field_name or "").casefold():
            return False
        c_occs = {cat.canonical_occupation(str(v)) for v in (c.allowed_values or [])}
        c_occs.discard(None)
        if not c_occs:
            return False
        # Every occupation allowed by source must be represented, and agricultural_worker != farmer
        return all(ro in c_occs for ro in req.allowed_values)

    if req.field == "category":
        if ctype != "category" and "social_category" not in (c.field_name or "").casefold():
            return False
        c_cats = {cat.canonical_category(str(v)) for v in (c.allowed_values or [])}
        c_cats.discard(None)
        return bool(c_cats) and all(rc in c_cats for rc in req.allowed_values)

    if req.field == "gender":
        if ctype != "gender":
            return False
        c_gen = {cat.canonical_gender(str(v)) for v in (c.allowed_values or [])}
        return all(rg in c_gen for rg in req.allowed_values)

    if req.field == "marital_status":
        return any(k in st for k in ("marital", "widow", "divorced", "destitute"))

    if req.field == "registration":
        return any(k in st for k in ("register", "bocw", "shram", "udyam", "labour card", "labor card", "employment exchange"))

    if req.field == "minority_status":
        return "minority" in st

    if req.field == "bpl":
        return any(k in st for k in ("bpl", "poverty", "antyodaya", "aay"))

    if req.field == "area_type":
        return any(v in st for v in req.allowed_values)

    if req.polarity == "negative" and req.operator == "exclude":
        ok, _ = _criterion_matches_exclusion(c, req.field)
        return ok

    return False


def _eval_group_bool(group, atom_truth: dict[int, bool]) -> bool:
    """Evaluate a ConditionGroup against boolean assignments to criterion object ids."""
    vals = []
    for c in group.conditions:
        if id(c) in atom_truth:
            vals.append(atom_truth[id(c)])
    for g in getattr(group, "subgroups", []) or []:
        if any(id(c) in atom_truth for c, _ in criteria_with_paths(g)):
            vals.append(_eval_group_bool(g, atom_truth))
    if not vals:
        return True
    return all(vals) if group.operator.value == "AND" else any(vals)


def verify_logical_structure(rules, reqs: list[Requirement]) -> list[str]:
    """Source-aware AND/OR logical verification with bounded truth-table checks."""
    problems: list[str] = []
    placed = list(criteria_with_paths(rules.root_group))

    # Group source requirements by group_id (OR groups) vs standalone mandatory (AND)
    or_groups: dict[str, list[Requirement]] = {}
    standalone: list[Requirement] = []
    for r in reqs:
        if not r.mandatory or r.field in ("withdrawn", "citizenship") or r.operator == "unknown":
            continue
        if r.group_id and r.group_operator == "OR":
            or_groups.setdefault(r.group_id, []).append(r)
        else:
            standalone.append(r)

    # 1. Standalone mandatory requirements must NOT sit inside an OR group with alternatives
    for r in standalone:
        if r.field not in ELIGIBILITY_FIELDS:
            continue
        impls = [(c, p) for c, p in placed if _criterion_matches_req(c, r)]
        if impls and all(_loosened(p) for _, p in impls):
            problems.append(
                f"logical_grouping: {r.field.replace('_', ' ')} {r.value:g} is mandatory in the source but sits in an OR group"
            )

    # 2. Genuine OR groups in source MUST be represented as an OR group in rules (bounded truth-table check)
    for gid, members in or_groups.items():
        if len(members) < 2:
            continue
        member_impls = [[(c, p) for c, p in placed if _criterion_matches_req(c, m)] for m in members]
        if any(not im for im in member_impls):
            continue  # omission check handles missing branches
        # Verify truth-table equivalence across all matched members (capped at 6 atoms = 64 rows)
        if len(members) <= 6:
            atom_groups = [[id(c) for c, _ in im] for im in member_impls]
            mismatched = False
            for combo in itertools.product((False, True), repeat=len(members)):
                src_val = any(combo)
                assignment: dict[int, bool] = {}
                for bval, ids in zip(combo, atom_groups):
                    for cid in ids:
                        assignment[cid] = bval
                rule_val = _eval_group_bool(rules.root_group, assignment)
                if rule_val != src_val:
                    mismatched = True
                    break
            if mismatched:
                problems.append(
                    f"logical_grouping: '{members[0].quote[:90]}' offers OR alternatives that do not match the rule group logic"
                )
        else:
            # Fallback check: all members must share an enclosing OR group
            first_paths = [p for _, p in member_impls[0]]
            if not all(any(_shared_or_group(fp, p) for fp in first_paths for _, p in im) for im in member_impls[1:]):
                problems.append(
                    f"logical_grouping: '{members[0].quote[:90]}' offers alternatives but the rules require both"
                )

    return problems


# --------------------------------------------------------------------------- #
# Direction B: Reject unsupported additions in rules (extra states, occupations, categories)
# --------------------------------------------------------------------------- #
def verify_value_set_coverage(criterion, quote: str) -> Optional[str]:
    """Ensure allowed_values/excluded_values do not add unsupported states, occupations, or categories."""
    ctype = criterion.condition_type.value
    if not quote:
        return None

    # 1. State allowed_values: every allowed state must appear in the quotation (canonicalized!)
    if ctype == "state" and criterion.allowed_values:
        if ist.is_all_india_text(quote):
            return None
        mentions = ist.find_state_mentions_in_text(quote)
        # If quote has residence mentions, restrict to positive residence states
        res_states = {m.state for m in mentions if m.is_residence and not m.negated}
        all_pos_states = {m.state for m in mentions if not m.negated}
        supported = res_states or all_pos_states
        extras = []
        for v in criterion.allowed_values:
            cv = ist.canonical_state(v)
            if cv in (None, ist.CENTRAL):
                if str(v).strip().casefold() not in ("all", "all india", "india", "central", "national"):
                    extras.append(str(v))
                continue
            if cv not in supported:
                extras.append(str(v))
        if extras:
            return f"unsupported_addition: state {extras} not supported by quotation (source allows {sorted(supported)})"

    # 2. Occupation allowed_values: every allowed occupation must be supported by quotation
    if ctype == "occupation" and criterion.allowed_values:
        src_occs = {c for c, _, _ in cat.find_occupations_in_text(quote)}
        # Allow synonyms explicitly mapped to canonical occupation keys
        extras = []
        for v in criterion.allowed_values:
            cv = cat.canonical_occupation(str(v))
            if cv is None:
                if str(v).strip().casefold() not in quote.casefold():
                    extras.append(str(v))
                continue
            if cv not in src_occs:
                # Special allowance: generic 'worker' in rules matches 'registered_worker' in source
                if cv == "worker" and "registered_worker" in src_occs:
                    continue
                extras.append(str(v))
        if extras:
            return f"unsupported_addition: occupation {extras} not supported by quotation (source states {sorted(src_occs)})"

    # 3. Social category allowed_values: reject extra unsupported categories (e.g. OBC when source says SC/ST)
    if ctype == "category" and criterion.allowed_values:
        src_cats = {c for c, _, _ in cat.find_categories_in_text(quote)}
        extras = []
        for v in criterion.allowed_values:
            cc = cat.canonical_category(str(v))
            if cc and cc not in src_cats:
                extras.append(str(v))
        if extras:
            return f"unsupported_addition: social category {extras} not supported by quotation (source states {sorted(src_cats)})"

    return None


# --------------------------------------------------------------------------- #
# Completeness: every mandatory source requirement needs a structural rule
# --------------------------------------------------------------------------- #
def omitted_requirements(rules, source_text: str) -> list[str]:
    """Structural omissions, polarity inversions, subject mismatches, withdrawals, and logic errors."""
    problems: list[str] = []
    reqs = parse_requirements(source_text)
    if any(r.field == "withdrawn" for r in reqs):
        w = next(r for r in reqs if r.field == "withdrawn")
        problems.append(f"scheme_withdrawn: {w.review_reason}")
        return problems

    placed = list(criteria_with_paths(rules.root_group))
    rule_criteria = [c for c, _ in placed]
    facts = [f for f in parse_numeric_facts(source_text) if f.field in ELIGIBILITY_FIELDS and not f.optional]

    # Exceptions/relaxations alter the stated limit; do not let a machine choose between them
    if any(f.exception for f in facts) or any(r.conditional for r in reqs):
        problems.append("ambiguous_exception: source states a relaxation or conditional exception to an eligibility limit; review required")

    # Track OR-group IDs so numeric facts inside a valid OR group aren't flagged as standalone omissions
    seen_num_keys = set()
    for r in reqs:
        if r.field in ELIGIBILITY_FIELDS:
            if not r.mandatory:
                continue
            key = (r.field, r.operator, r.exclusive, round(float(r.value), 2) if r.value is not None else None)
            if key in seen_num_keys:
                continue
            seen_num_keys.add(key)
            if r.operator == "unknown":
                if r.uncertain:
                    problems.append(f"unclassified_requirement: {r.field} value {r.value:g} has no clear comparison in '{r.quote[:90]}'")
                continue
            if r.value is None:
                if not any(criterion_field(c) == r.field or (r.field == "disability_pct" and c.condition_type.value == "disability") for c in rule_criteria):
                    problems.append(f"omitted_condition: source states a {r.field.replace('_', ' ')} requirement but no rule implements it")
                continue
            implementers = [(c, p) for c, p in placed if _criterion_matches_req(c, r)]
            if not implementers:
                side = "minimum" if r.operator in ("gte", "gt") else "maximum"
                problems.append(
                    f"omitted_condition: source states {side} {r.field.replace('_', ' ')} {float(r.value):g}"
                    f"{' (exclusive)' if r.exclusive else ''} but no rule implements that field, operator and value"
                )
        elif r.field == "state" and r.mandatory:
            if r.polarity == "positive":
                for st in r.allowed_values:
                    if not any(
                        c.condition_type.value == "state"
                        and any(ist.same_state(st, str(v)) for v in (c.allowed_values or []))
                        for c in rule_criteria
                    ):
                        problems.append(f"omitted_condition: source restricts residence to {st} but no state rule allows it")
            else:
                for st in r.excluded_values:
                    if not any(
                        c.condition_type.value == "state"
                        and any(ist.same_state(st, str(v)) for v in (c.excluded_values or []))
                        for c in rule_criteria
                    ):
                        problems.append(f"omitted_condition: source excludes residence in {st} but no state rule excludes it")
        elif r.field == "occupation" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append(
                    f"omitted_condition: source restricts occupation to {list(r.allowed_values)} but no rule structurally implements it"
                )
        elif r.field == "category" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append(
                    f"omitted_condition: source restricts social category to {list(r.allowed_values)} but no rule implements it"
                )
        elif r.field == "gender" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append(f"omitted_condition: source restricts gender to {list(r.allowed_values)} but no rule implements it")
        elif r.field == "marital_status" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append("omitted_condition: source states a marital status requirement missing from extracted rules")
        elif r.field == "registration" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append("omitted_condition: source states a registration requirement missing from extracted rules")
        elif r.field == "minority_status" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append("omitted_condition: source states a minority status requirement missing from extracted rules")
        elif r.field == "bpl" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append("omitted_condition: source states a BPL requirement missing from extracted rules")
        elif r.field == "area_type" and r.mandatory:
            if not any(_criterion_matches_req(c, r) for c in rule_criteria):
                problems.append(f"omitted_condition: source restricts area to {list(r.allowed_values)} but no rule implements it")
        elif r.polarity == "negative" and r.operator == "exclude":
            matched = False
            pol_errs: list[str] = []
            for c in rule_criteria:
                ok, pe = _criterion_matches_exclusion(c, r.field)
                if ok:
                    matched = True
                    break
                if pe:
                    pol_errs.append(pe)
            if not matched:
                if pol_errs:
                    problems.extend(pol_errs)
                else:
                    problems.append(
                        f"omitted_condition: source excludes '{r.field}' but no rule structurally implements that exclusion"
                    )

    # Check income subject alignment for every income criterion against source facts
    for c in rule_criteria:
        if c.condition_type.value == "income" or criterion_field(c) == "income":
            subj_err = check_income_subject(source_text, c.field_name, [f for f in facts if f.field == "income"])
            if subj_err:
                problems.append(subj_err)

    # Logical grouping verification (supports genuine OR groups + rejects flattened/loosened rules!)
    problems.extend(verify_logical_structure(rules, reqs))

    return list(dict.fromkeys(problems))
