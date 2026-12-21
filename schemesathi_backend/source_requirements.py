"""Field-aware, deterministic reading of official eligibility text.

The verifier must never accept a rule because a number or keyword merely *appears* in a quotation.
This module parses source text into structured facts (field, side, inclusiveness, value, unit period,
subject) and compares them with the *structural* parts of extracted rules (condition type, field name,
bounds, allowed/excluded values and group nesting). Rule descriptions are never used as proof.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

# --------------------------------------------------------------------------- #
# Numeric facts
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
_EXCEPTION = re.compile(r"\b(?:relax(?:ed|able|ation)|(?:for|in\s+case\s+of)\s+(?:sc|st|obc|ews|women|woman|pwd|pwds|divyang|ex-?servicemen|"
                        r"disabled|handicapped|widows?)\b[^.;]{0,40}\d|except(?:ion)?\s+for|provided\s+that|unless)\b")
_ELIGIBILITY_WORDS = re.compile(r"\b(?:eligible|eligibility|must|shall|should|only|applicants?|beneficiar\w+|candidates?|aged?|resident|criteria|qualif\w+)\b")

ELIGIBILITY_FIELDS = ("age", "income", "disability_pct", "household_size", "land_area",
                      "experience_years", "residence_years", "marks_pct")
_EXEMPT = {"amount", "percent_benefit", "percent_other", "unknown", "date"}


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

    @property
    def key(self):
        return (self.field, self.side, self.exclusive, round(self.value, 2))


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


def _field_of(clean: str, m: re.Match) -> tuple[str, Optional[str], Optional[str]]:
    """Return (field, income-period, subject) for a number occurrence from its *local* context."""
    after_full = clean[m.end():m.end() + 60]
    before_full = clean[max(0, m.start() - 60):m.start()]
    after = re.split(r"[.;]\s|:\s", after_full)[0]
    before = re.split(r"[.;]\s", before_full)[-1]
    period = None
    if re.search(r"\b(?:per\s+month|monthly|p\.?\s?m\b)|/\s*month", after[:40] + " " + before[-30:]):
        period = "monthly"
    elif re.search(r"\b(?:per\s+(?:annum|year)|annual(?:ly)?|yearly|p\.?\s?a\b)", after[:40] + " " + before[-40:]):
        period = "annual"
    subject = "household" if re.search(r"\b(?:family|household)\b", before[-40:] + " " + after[:30]) else (
        "applicant" if re.search(r"\b(?:personal|individual|applicant'?s?\s+own)\b", before[-40:] + " " + after[:30]) else None)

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
    income_after = re.match(r"^\s*(?:per\s+(?:annum|year|month)\s+)?(?:annual\s+|monthly\s+)?(?:family\s+|household\s+)?(?:income|salary)", after)
    income_before = _last(r"\b(?:income|salary|earnings?|earning)\b", before)
    nearer_age = income_before is not None and _last(r"\b(?:aged?|old)\b", before) is not None and _last(r"\b(?:aged?|old)\b", before) > income_before
    if income_after or (income_before is not None and len(before) - income_before <= 60 and not nearer_age
                        and not re.search(r"\d", before[income_before:])
                        and (cur or unit or re.search(r"(?:rs\.?|₹|inr|rupees?)", before[income_before:]))):
        return "income", period, subject
    if re.match(r"^\s*(?:years?|yrs?)\b", after) or re.search(r"\b(?:age|aged|old)\s*(?:of|is|between|:)?\s*$", before):
        tail = after[:60]
        if re.match(r"^\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|service|standing|in\s+(?:operation|business|existence)|working)", tail):
            return "experience_years", None, subject
        if re.match(r"^\s*(?:years?|yrs?)\s*(?:of\s+)?(?:residen\w*|domicile)|^\s*(?:years?|yrs?)\s+in\s+(?:the\s+)?state|^\s*(?:years?|yrs?)\s+continuous", tail):
            return "residence_years", None, subject
        if re.match(r"^\s*(?:years?|yrs?)\s*(?:of\s+age|old)", tail):
            return "age", None, subject
        families = {"age": _last(r"\b(?:age|aged|old|birth)\b", before),
                    "residence_years": _last(r"\b(?:resid\w*|domicile|living|staying|lived)\b", before),
                    "experience_years": _last(r"\b(?:experience|service|standing|operating|registered|working)\b", before)}
        families = {k: v for k, v in families.items() if v is not None}
        if families:
            return max(families, key=families.get), None, subject
        return "age", None, subject  # bare "N years" with no competing context
    if cur or unit or re.search(r"\b(?:rupees?|rs\.?)\b", after[:12]):
        return "amount", period, subject
    if 1900 <= float(m.group("num")) <= 2100 and not unit:
        return "date", None, subject
    return "unknown", period, subject


def _side(clean: str, m: re.Match) -> tuple[Optional[str], bool]:
    before, after = clean[max(0, m.start() - 45):m.start()], clean[m.end():m.end() + 40]
    side, excl = None, False
    if _RANGE_TO_AFTER.match(after) or (_BETWEEN_BEFORE.search(before) and _RANGE_AND_AFTER.match(after)):
        return "lower", False                      # "18 to 40", "between 18 and 40"
    if _RANGE_TO_BEFORE.search(before) or _RANGE_AND_BEFORE.search(before):
        return "upper", False
    cues = [c for c in _CUE_RE.finditer(before)
            if not re.search(r"\d", before[c.end():]) and len(before) - c.end() <= 22
            and not (_OWNED_BY_PREVIOUS.search(before[:c.start()]) and re.search(r"\b(?:and|or|but)\b", before[c.end():]))]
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
    """Every number in the text with its field, comparison side, inclusiveness and clause."""
    clean = _clean(text)
    raw: list[tuple[re.Match, str, Optional[str], Optional[str]]] = []
    for m in _NUM.finditer(clean):
        seg_start = max(clean.rfind(". ", 0, m.start()), clean.rfind("; ", 0, m.start()), -1) + 1
        if re.match(r"^\s*\(?\d+[.)]\s", clean[seg_start:m.end() + 2]) and m.start() - seg_start <= 4:
            continue  # list numbering such as "1." or "(2)"
        field, period, subject = _field_of(clean, m)
        raw.append((m, field, period, subject))
    facts: list[Fact] = []
    facts_prev = None
    for i, (m, field, period, subject) in enumerate(raw):
        if field == "unknown":
            # "at least 18 but under 40 years of age": inherit the unit from the adjoining number.
            nxt = raw[i + 1] if i + 1 < len(raw) else None
            if nxt and nxt[1] != "unknown" and clean[m.end():nxt[0].start()].strip() and len(clean[m.end():nxt[0].start()]) <= 28 \
                    and not re.search(r"[.;:]", clean[m.end():nxt[0].start()]) \
                    and re.fullmatch(r"\s*(?:years?|yrs?)?\s*(?:but|and|to|or|-|–|—)?\s*(?:not\s+)?(?:[a-z]+\s+){0,3}(?:rs\.?|inr|₹)?\s*", clean[m.end():nxt[0].start()]):
                field, period, subject = nxt[1], nxt[2], nxt[3]
        if field in ("amount", "unknown") and facts_prev is not None and facts_prev[0] in ELIGIBILITY_FIELDS:
            gap = clean[facts_prev[3].end():m.start()]
            if re.fullmatch(r"\s*(?:years?|yrs?|%|lakhs?|lacs?)?\s*(?:to|-|–|—|and)\s*", gap):
                field, period, subject = facts_prev[0], facts_prev[1], facts_prev[2]   # end of a range keeps its field
        facts_prev = (field, period, subject, m)
        side, excl = _side(clean, m)
        s0 = max(clean.rfind(". ", 0, m.start()), clean.rfind("; ", 0, m.start()), -1) + 1
        e0 = clean.find(". ", m.end())
        clause = clean[s0:e0 if e0 != -1 else len(clean)].strip()
        facts.append(Fact(field, side, excl, _scaled(m.group("num"), m.group("unit")), clause, period, subject,
                          bool(_OPTIONAL.search(clause)), bool(_EXCEPTION.search(clause))))
    return facts


# --------------------------------------------------------------------------- #
# Mapping extracted rules onto the same field vocabulary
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
        # e.g. an AGE-typed rule whose field is really household size or land area
        return by_name
    return by_type or by_name


def structural_text(c) -> str:
    """Everything a criterion *structurally* says. Deliberately excludes description and question."""
    parts = [c.condition_type.value, c.field_name or ""]
    parts += [str(v) for v in (c.allowed_values or [])] + [str(v) for v in (c.excluded_values or [])]
    return " ".join(parts).casefold().replace("_", " ")


def criteria_with_paths(group, path=()):
    """Yield (criterion, ancestor groups) so grouping can be checked."""
    for c in group.conditions:
        yield c, path + (group,)
    for g in getattr(group, "subgroups", []) or []:
        yield from criteria_with_paths(g, path + (group,))


def _loosened(path) -> bool:
    """True when the criterion sits in an OR group with alternatives, i.e. it is not mandatory."""
    for g in path:
        if g.operator.value == "OR" and len(g.conditions) + len(getattr(g, "subgroups", []) or []) > 1:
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
# Checking one rule bound against its quotation (field aware)
# --------------------------------------------------------------------------- #
def check_bound(quote: str, field: str, value: float, *, lower: bool, exclusive: bool,
                label: str, criterion_is_annual: bool = True) -> Optional[str]:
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
        return (f"{label} {value:g} requires {'exclusive' if exclusive else 'inclusive'} {want} bound; "
                f"quotation states the {'inclusive' if exclusive else 'exclusive'} one")
    if field == "income":
        if any(f.period == "monthly" for f in stated) and criterion_is_annual:
            return "Monthly income threshold cannot ground an annual income limit"
    return None


# --------------------------------------------------------------------------- #
# Completeness: every mandatory source requirement needs a structural rule
# --------------------------------------------------------------------------- #
STATES = (
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi", "Jammu and Kashmir", "Ladakh",
    "Puducherry", "Chandigarh", "Andaman and Nicobar Islands", "Lakshadweep", "Dadra and Nagar Haveli and Daman and Diu",
)
_STATE_RE = "|".join(sorted((re.escape(s.casefold()) for s in STATES), key=len, reverse=True))
_RESIDENCE = re.compile(rf"\b(?:resident\w*|domicile\w*|native\w*|permanent\s+resident\w*|bona\s*fide\s+(?:resident|citizen)\w*|"
                        rf"belong\w*\s+to|living\s+in|residing\s+in|citizens?\s+of)\b[^.;]{{0,45}}?\b(?P<state>{_STATE_RE})\b"
                        rf"|\b(?P<state2>{_STATE_RE})\s+(?:state\s+)?(?:resident|domicile|native)s?\b")
_NEG = r"(?:not\s+eligible|ineligible|not\s+(?:be\s+)?(?:entitled|permitted|allowed|covered)|excluded?|shall\s+not|must\s+not|cannot|should\s+not|no\s+member)"
_VEHICLE = re.compile(r"\b(?:own(?:s|ing|ed)?|possess(?:es|ing)?|having|has|have|with|registered)\b[^.;]{0,25}\b(?:four[-\s]?wheel\w*|two[-\s]?wheel\w*|three[-\s]?wheel\w*|motor\s*(?:vehicle|cycle|car)s?|"
                      r"cars?|jeep|tractors?|vehicles?|bike|scooter)\b|\b(?:vehicle|car|four[-\s]?wheeler|tractor)\s+owners?\b")
_STRUCT_VEHICLE = re.compile(r"vehicle|wheeler|\bcar\b|motor|tractor|bike|scooter")
_TAX = re.compile(r"\bincome[-\s]*tax\s*(?:pay(?:er|ee)s?|assessees?|return)\b|\b(?:pay|paying|assessed\s+to)\s+income[-\s]*tax\b")
_GOVT = re.compile(r"\b(?:government|govt\.?|public\s+sector)\s+(?:employees?|servants?|staff|service)\b")
_DISABLED = re.compile(r"\b(?:person|persons|people|applicants?)\s+with\s+(?:\d+\s*%\s*)?(?:disabilit\w+|benchmark)|\b(?:divyang\w*|disabled|physically\s+handicapped|differently\s+abled)\b")


COMPARISON_NEGATION = re.compile(r"\b(?:must|shall|should|cannot|can\s*not|may)\s+not\s+(?:be\s+)?(?:exceed\w*|more|less|greater|lower|higher|below|above|under|over|younger|older)\b|\bnot\s+(?:be\s+)?(?:more|less|greater|lower|higher|older|younger)\s+than\b|\bnot\s+exceed\w*")


def strip_comparison_negation(text: str) -> str:
    """'must not exceed 40' is a bound, not an exclusion clause."""
    return COMPARISON_NEGATION.sub(" ", text)


def _segments(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;!?])\s+|\n+", _clean(text)) if s.strip()]


def omitted_requirements(rules, source_text: str) -> list[str]:
    """Structural omissions: mandatory source requirements no extracted rule actually implements."""
    problems: list[str] = []
    placed = list(criteria_with_paths(rules.root_group))
    rule_criteria = [c for c, _ in placed]
    facts = [f for f in parse_numeric_facts(source_text) if f.field in ELIGIBILITY_FIELDS and not f.optional]

    # -- exceptions/relaxations alter the stated limit; do not let a machine choose between them
    if any(f.exception for f in facts):
        problems.append("ambiguous_exception: source states a relaxation or conditional exception to an eligibility limit; review required")

    # -- numeric requirements
    seen = set()
    for f in facts:
        if f.key in seen:
            continue
        seen.add(f.key)
        if f.side is None and f.field != "disability_pct":
            if _ELIGIBILITY_WORDS.search(f.clause):
                problems.append(f"unclassified_requirement: {f.field} value {f.value:g} has no clear comparison in '{f.clause[:90]}'")
            continue
        implementers = [(c, p) for c, p in placed if criterion_field(c) == f.field and _bound_matches(c, f)]
        if not implementers:
            side = "minimum" if f.side != "upper" else "maximum"
            problems.append(f"omitted_condition: source states {side} {f.field.replace('_', ' ')} {f.value:g}"
                            f"{' (exclusive)' if f.exclusive else ''} but no rule implements that field, operator and value")
        elif all(_loosened(p) for _, p in implementers):
            problems.append(f"logical_grouping: {f.field.replace('_', ' ')} {f.value:g} is mandatory in the source but sits in an OR group")

    # -- the source mentions a disability condition without any numeric threshold the rules can hold
    segs = _segments(source_text)
    if any(_DISABLED.search(s) and _ELIGIBILITY_WORDS.search(s) for s in segs):
        if not any(criterion_field(c) == "disability_pct" or c.condition_type.value == "disability" for c in rule_criteria):
            problems.append("omitted_condition: source states a disability requirement but no rule implements it")

    # -- residence in a named state
    for s in segs:
        for m in _RESIDENCE.finditer(s):
            state = m.group("state") or m.group("state2")
            if re.search(_NEG, s[:m.start()]) or re.search(r"\b(?:outside|other\s+than)\b", s[max(0, m.start() - 25):m.start()]):
                continue
            if not any(c.condition_type.value == "state" and any(state == str(v).casefold() for v in (c.allowed_values or []))
                       for c in rule_criteria):
                problems.append(f"omitted_condition: source restricts residence to {state.title()} but no state rule allows it")
            break

    # -- exclusions (negative polarity)
    for s in segs:
        if not re.search(_NEG, strip_comparison_negation(s)):
            continue
        for label, pattern, implemented in (
            ("vehicle_ownership", _VEHICLE, lambda c: bool(_STRUCT_VEHICLE.search(structural_text(c)))),
            ("income_tax_payer", _TAX, lambda c: "tax" in structural_text(c)),
            ("government_employee", _GOVT, lambda c: bool(re.search(r"govt|government|public sector|employee", structural_text(c)))),
        ):
            if pattern.search(s) and not any(implemented(c) for c in rule_criteria):
                problems.append(f"omitted_condition: source excludes '{label}' but no rule structurally implements that exclusion")

    # -- alternatives joined by 'or' across different fields must be an OR group
    for s in segs:
        sf = [f for f in parse_numeric_facts(s) if f.field in ELIGIBILITY_FIELDS and not f.optional and f.side]
        for a, b in zip(sf, sf[1:]):
            if a.field != b.field and re.search(r"\bor\b", s[s.find(str(int(a.value))) if str(int(a.value)) in s else 0:]) \
                    and not re.search(r"\band\b", re.sub(r"\band\s+(?:above|below|over|under|older|younger|more|less)", "", s)):
                ia = [p for c, p in placed if criterion_field(c) == a.field and _bound_matches(c, a)]
                ib = [p for c, p in placed if criterion_field(c) == b.field and _bound_matches(c, b)]
                if ia and ib and not (_loosened(ia[0]) and _loosened(ib[0])):
                    problems.append(f"logical_grouping: '{s[:90]}' offers alternatives but the rules require both")
    return list(dict.fromkeys(problems))
