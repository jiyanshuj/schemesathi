"""Comprehensive backend correctness, privacy, local AI retrieval & API tests."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import eligibility_engine as ee
import evidence
import form as form_mod
import main
import user_profile_service as ups


class _Result:
    def __init__(self, inserted_id=None, matched_count=0, upserted_id=None):
        self.inserted_id = inserted_id
        self.matched_count = matched_count
        self.upserted_id = upserted_id


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=1):
        if isinstance(key, str):
            self._docs.sort(key=lambda d: str(d.get(key) or ""), reverse=(direction < 0))
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class InMemoryCollection:
    """Minimal isolated Mongo-compatible collection for offline FastAPI route tests."""

    def __init__(self):
        self.docs: list[dict] = []

    @staticmethod
    def _matches(doc: dict, filt: dict) -> bool:
        for k, v in (filt or {}).items():
            if k == "$and":
                if not all(InMemoryCollection._matches(doc, sub) for sub in v):
                    return False
                continue
            if k == "$or":
                if not any(InMemoryCollection._matches(doc, sub) for sub in v):
                    return False
                continue
            val = doc
            for part in k.split("."):
                val = val.get(part) if isinstance(val, dict) else None
            if isinstance(v, dict):
                if "$ne" in v and val == v["$ne"]:
                    return False
                if "$gte" in v and (val is None or str(val) < str(v["$gte"])):
                    return False
                continue
            if hasattr(v, "pattern"):
                if not (isinstance(val, str) and v.search(val)):
                    return False
                continue
            if val != v:
                return False
        return True

    def find_one(self, filt=None, projection=None, sort=None):
        matches = [deepcopy(d) for d in self.docs if self._matches(d, filt or {})]
        if not matches:
            return None
        doc = matches[0]
        if projection and projection.get("_id") == 0:
            doc.pop("_id", None)
        return doc

    def find(self, filt=None, projection=None):
        matches = [deepcopy(d) for d in self.docs if self._matches(d, filt or {})]
        return _Cursor(matches)

    def insert_one(self, doc: dict):
        copy = deepcopy(doc)
        copy.setdefault("_id", uuid4().hex)
        self.docs.append(copy)
        return _Result(inserted_id=copy["_id"])

    def update_one(self, filt: dict, ops: dict, upsert: bool = False):
        for i, d in enumerate(self.docs):
            if self._matches(d, filt):
                self._apply_ops(self.docs[i], ops, is_insert=False)
                return _Result(matched_count=1)
        if upsert:
            new_doc = {"_id": uuid4().hex}
            for k, v in filt.items():
                if not k.startswith("$"):
                    new_doc[k] = v
            self._apply_ops(new_doc, ops, is_insert=True)
            self.docs.append(new_doc)
            return _Result(upserted_id=new_doc["_id"])
        return _Result(matched_count=0)

    def find_one_and_update(self, filt: dict, ops: dict, upsert: bool = False, return_document=None):
        res = self.update_one(filt, ops, upsert=upsert)
        if res.matched_count or res.upserted_id:
            return self.find_one(filt)
        return None

    @staticmethod
    def _set_nested(doc: dict, path: str, value):
        parts = path.split(".")
        cur = doc
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = value

    @staticmethod
    def _unset_nested(doc: dict, path: str):
        parts = path.split(".")
        cur = doc
        for part in parts[:-1]:
            if not isinstance(cur.get(part), dict):
                return
            cur = cur[part]
        cur.pop(parts[-1], None)

    def _apply_ops(self, doc: dict, ops: dict, is_insert: bool):
        set_keys = set(ops.get("$set", {}))
        unset_keys = set(ops.get("$unset", {}))
        for sk in set_keys:
            for uk in unset_keys:
                if sk == uk or sk.startswith(uk + ".") or uk.startswith(sk + "."):
                    raise ValueError(f"MongoDB WriteError conflict at path '{sk}' vs '{uk}'")
        if is_insert:
            for k, v in ops.get("$setOnInsert", {}).items():
                self._set_nested(doc, k, deepcopy(v))
        for k, v in ops.get("$set", {}).items():
            self._set_nested(doc, k, deepcopy(v))
        for k in ops.get("$unset", {}):
            self._unset_nested(doc, k)


def test_income_parsing_rejects_bool_and_malformed_comma_lakh():
    assert ee.CitizenProfile(annual_income=True).get_parsed_income() is None
    assert ee.CitizenProfile(annual_income=False).get_parsed_income() is None
    assert ee.CitizenProfile(annual_income="1,25,000 Lakh").get_parsed_income() is None
    assert ee.CitizenProfile(annual_income="2.5 Lakh").get_parsed_income() == 250000.0
    assert ee.CitizenProfile(annual_income="₹2,50,000").get_parsed_income() == 250000.0
    assert ee.CitizenProfile(annual_income="Up to ₹1,00,000").get_parsed_income() is None
    assert ee.CitizenProfile(annual_income=180000).get_parsed_income() == 180000.0


def test_calculate_age_prefers_valid_dob_and_falls_back_to_age():
    p_both = ee.CitizenProfile(dob="1990-01-01", age=20)
    assert p_both.calculate_age() >= 36
    assert ee.CitizenProfile(age=29).calculate_age() == 29


def test_eligibility_fixes_peri_urban_education_state_exclusion_and_disability():
    eng = ee.EligibilityEngine()

    # 1. peri_urban is no longer dropped as unknown
    c_area = ee.Criterion(
        rule_id="r_area",
        condition_type=ee.ConditionType.CUSTOM,
        field_name="area_type",
        description="Eligible area",
        allowed_values=["rural", "peri_urban"],
    )
    assert eng._evaluate_criterion(c_area, ee.CitizenProfile(area_type="peri_urban"))[0] == ee.EvaluationStatus.ELIGIBLE

    # 2. EDUCATION with empty allowed_values -> unrestricted (ELIGIBLE)
    c_edu = ee.Criterion(
        rule_id="r_edu",
        condition_type=ee.ConditionType.EDUCATION,
        field_name="education_course",
        description="Any education",
        allowed_values=None,
    )
    assert eng._evaluate_criterion(c_edu, ee.CitizenProfile(study_level="College"))[0] == ee.EvaluationStatus.ELIGIBLE

    # 3. STATE excluded_values normalizes ' (nct)' suffix consistently
    c_st = ee.Criterion(
        rule_id="r_st",
        condition_type=ee.ConditionType.STATE,
        field_name="state",
        description="Exclude Delhi",
        excluded_values=["Delhi"],
    )
    assert eng._evaluate_criterion(c_st, ee.CitizenProfile(state="Delhi (NCT)"))[0] == ee.EvaluationStatus.INELIGIBLE

    # 4. DISABILITY max_value comparison + missing field_name == 'disability_percentage'
    c_dis = ee.Criterion(
        rule_id="r_dis",
        condition_type=ee.ConditionType.DISABILITY,
        field_name="pwd_status",
        description="Up to 80% disability",
        min_value=None,
        max_value=80.0,
    )
    assert eng._evaluate_criterion(c_dis, ee.CitizenProfile(pwd_status="Yes", disability_percentage=60.0))[0] == ee.EvaluationStatus.ELIGIBLE
    assert eng._evaluate_criterion(c_dis, ee.CitizenProfile(pwd_status="Yes", disability_percentage=80.0))[0] == ee.EvaluationStatus.ELIGIBLE
    assert eng._evaluate_criterion(c_dis, ee.CitizenProfile(pwd_status="Yes", disability_percentage=90.0))[0] == ee.EvaluationStatus.INELIGIBLE
    missing_res = eng._evaluate_criterion(c_dis, ee.CitizenProfile(pwd_status="Yes", disability_percentage=None))
    assert missing_res[0] == ee.EvaluationStatus.NEEDS_MORE_INFORMATION
    assert missing_res[2].field_name == "disability_percentage"


def test_document_alias_matching_without_false_bank_equivalence():
    assert ee._is_doc_present("Aadhaar Card", ["Aadhaar Card (UIDAI)"]) is True
    assert ee._is_doc_present("Income Certificate", ["Annual Income Certificate"]) is True
    assert ee._is_doc_present(
        "Aadhaar-linked Bank Account",
        ["Savings bank account or Jan Dhan account details with IFSC"],
    ) is False


def test_multilingual_local_retrieval_and_grounded_highlight(monkeypatch):
    quotes = [
        {
            "title": "PM-KISAN",
            "section": "Benefits & Farmers",
            "quote": "Eligible farmer households receive Rs 6000 per year assistance for agriculture.",
            "authority": "MoA",
            "reference": "PMK-1",
            "url": "https://pmkisan.gov.in",
            "retrieved_at": "2026-12-18",
        },
        {
            "title": "Pre-Matric Scholarship",
            "section": "Income Ceiling",
            "quote": "Annual family income limit shall not exceed Rs 2,50,000.",
            "authority": "MoSJE",
            "reference": "SCH-1",
            "url": "https://scholarships.gov.in",
            "retrieved_at": "2026-12-18",
        },
    ]

    hi_farm = evidence.answer("किसानों को कितना लाभ मिलता है?", quotes)
    assert hi_farm["answer"] == quotes[0]["quote"]
    assert "farmer" in hi_farm.get("matched_concepts", [])

    mr_inc = evidence.answer("वार्षिक उत्पन्न मर्यादा काय आहे?", quotes)
    assert mr_inc["answer"] == quotes[1]["quote"]

    unrelated = evidence.answer("quantum astrophysics spaceship banana", quotes)
    assert unrelated["mode"] == "unavailable" and unrelated["answer"] is None

    # Mock local FLAN-T5 Seq2Seq span returning lowercase substring -> preserves original quote + exact casing
    class FakeTokenizer:
        def __call__(self, *a, **kw):
            return {"input_ids": [[1, 2]]}

        def decode(self, ids, skip_special_tokens=True):
            return "rs 6000 per year assistance"

    class FakeModel:
        def generate(self, **kw):
            return [[10, 11]]

    monkeypatch.setenv("LOCAL_MODEL_DIR", "fixture_local_dir")
    monkeypatch.setattr(evidence, "load_model", lambda _: (FakeTokenizer(), FakeModel()))
    grounded = evidence.answer("How much aid do farmers get?", quotes)
    assert grounded["mode"] == "local"
    assert grounded["highlight"] == "Rs 6000 per year assistance"
    assert grounded["answer"] == quotes[0]["quote"]


def test_rule_extractor_upper_age_and_disability_pct_remain_unapproved():
    rules = ee.StructuredRuleExtractor.extract_from_scheme(
        scheme_key="divyang_grant",
        name="Divyang Mobility Aid",
        state="All India",
        raw_eligibility="Applicant age up to 40 years with minimum 40% disability.",
        raw_documents="UDID Card, Aadhaar Card.",
    )
    assert rules.approval_status == ee.ApprovalStatus.PENDING_REVIEW
    age_crit = next(c for c in rules.root_group.conditions if c.condition_type == ee.ConditionType.AGE)
    pwd_crit = next(c for c in rules.root_group.conditions if c.condition_type == ee.ConditionType.DISABILITY)
    assert age_crit.max_value == 40.0
    assert pwd_crit.min_value == 40.0


def test_nullable_form_explicit_unset_cors_and_persistent_read_notifications(monkeypatch):
    fake_profiles = InMemoryCollection()
    fake_submissions = InMemoryCollection()
    fake_schemes = InMemoryCollection()

    monkeypatch.setattr(ups, "profiles_collection", fake_profiles)
    monkeypatch.setattr(ups, "legacy_form_collection", fake_submissions)
    monkeypatch.setattr(form_mod, "collection", fake_submissions)
    monkeypatch.setattr(main, "form_collection", fake_submissions)
    monkeypatch.setattr(main, "schemes_collection", fake_schemes)

    # Seed (1) open age-milestone scheme + (2) deadline-window scheme
    quote = "Applicants age minimum 18 years before application closing date."
    fake_schemes.docs.append({
        "scheme_key": "youth_aid",
        "name": "Youth Skill Aid",
        "state": "All India",
        "published": True,
        "approval_status": "approved",
        "is_active": True,
        "published_at": datetime.now(timezone.utc) - timedelta(days=5),
        "content_hash": "hash1",
        "data": {"title": "Youth Skill Aid", "level": "Central", "categories": ["Education"]},
        "structured_rules": {
            "scheme_key": "youth_aid",
            "rule_version": 1,
            "approval_status": "approved",
            "root_group": {
                "operator": "AND",
                "conditions": [{
                    "rule_id": "r_age",
                    "condition_type": "age",
                    "field_name": "dob",
                    "description": "Minimum 18 years",
                    "min_value": 18,
                    "is_mandatory": True,
                    "is_clear": True,
                }],
            },
            "required_documents": [],
        },
        "citations": [{
            "scheme_key": "youth_aid",
            "rule_version": 1,
            "state": "All India",
            "content_hash": "hash1",
            "page_hash": "ph1",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "url": "https://example.gov.in/youth",
            "title": "Youth Notice",
            "authority": "MoYAS",
            "reference": "Y-1",
            "section": "1",
            "quote": quote,
            "rule_ids": ["r_age"],
            "documents": [],
            "valid_until": (date.today() + timedelta(days=30)).isoformat(),
        }],
    })
    fake_schemes.docs.append({
        "scheme_key": "kerala_grant",
        "name": "Kerala Study Grant",
        "state": "Kerala",
        "published": True,
        "approval_status": "approved",
        "is_active": True,
        "published_at": datetime.now(timezone.utc) - timedelta(days=5),
        "content_hash": "hash2",
        "data": {"title": "Kerala Study Grant", "level": "State", "categories": ["Education"]},
        "structured_rules": {
            "scheme_key": "kerala_grant",
            "rule_version": 1,
            "approval_status": "approved",
            "application_end_date": (date.today() + timedelta(days=20)).isoformat(),
            "root_group": {
                "operator": "AND",
                "conditions": [{
                    "rule_id": "r_state",
                    "condition_type": "state",
                    "field_name": "state",
                    "description": "Kerala residents",
                    "allowed_values": ["Kerala"],
                    "is_mandatory": True,
                    "is_clear": True,
                }],
            },
            "required_documents": [],
        },
        "citations": [{
            "scheme_key": "kerala_grant",
            "rule_version": 1,
            "state": "Kerala",
            "content_hash": "hash2",
            "page_hash": "ph2",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "url": "https://kerala.gov.in/grant",
            "title": "Kerala Notice",
            "authority": "GoK",
            "reference": "K-1",
            "section": "1",
            "quote": quote,
            "rule_ids": ["r_state"],
            "documents": [],
            "valid_until": (date.today() + timedelta(days=30)).isoformat(),
        }],
    })

    client = TestClient(main.app)
    headers = {"X-Guest-Token": uuid4().hex + uuid4().hex}

    # 1. Submit with local_residence_outside omitted -> MUST stay None/absent (not False!)
    r_sub = client.post("/submit", headers=headers, json={
        "full_name": "Asha Nair",
        "state": "Kerala",
        "dob": "2010-06-01",
    })
    assert r_sub.status_code == 200
    prof = client.get("/profile", headers=headers).json()
    assert prof.get("local_residence_outside") is None
    assert "local_residence_outside" not in prof

    # 2. Save disability_percentage, then explicitly clear it via None ($unset)
    assert client.put("/profiles/me", headers=headers, json={"disability_percentage": 45.0}).json()["disability_percentage"] == 45.0
    cleared = client.put("/profiles/me", headers=headers, json={"disability_percentage": None, "reminders_enabled": True}).json()
    assert "disability_percentage" not in cleared

    # 3. Upcoming milestones includes future age milestone (even when dob is present!) + deadline
    ms = client.get("/upcoming-milestones", headers=headers).json()["milestones"]
    assert any(m.get("milestone_date") == "2028-06-01" for m in ms)
    assert any("deadline" in m.get("subtitle", "").lower() for m in ms)

    # 4. Notifications read yesterday stays read today!
    notif_before = client.get("/notifications", headers=headers).json()
    assert notif_before["unread_count"] >= 1
    assert client.put("/profiles/me", headers=headers, json={"notifications_read_at": datetime.now(timezone.utc).isoformat()}).status_code == 200
    # Backdate BOTH updated_at & notifications_read_at by 1 day to simulate "yesterday"
    yesterday_dt = datetime.now(timezone.utc) - timedelta(days=1)
    fake_profiles.docs[0]["notifications_read_at"] = yesterday_dt
    fake_profiles.docs[0]["updated_at"] = yesterday_dt - timedelta(hours=1)
    notif_today = client.get("/notifications", headers=headers).json()
    assert notif_today["unread_count"] == 0

    # 5. Household size < 1 rejected cleanly with 422
    assert client.put("/profiles/me", headers=headers, json={"household_size": 0}).status_code == 422


def test_real_mongodb_nullable_form_clear_all_zero_false_and_duplicate_submit():
    """Executes directly against conftest's isolated real MongoDB test database (zero Atlas mutation)."""
    uid = "mongo_test_" + uuid4().hex
    email = f"{uid}@example.org"

    # Explicit None for BOTH household_size and documents on brand-new insert -> zero $set/$unset conflict
    res1 = form_mod.save_form(form_mod.FormData(
        clerk_user_id=uid,
        email=email,
        full_name="Test Citizen",
        household_size=None,
        documents=None,
        local_residence_outside=False,
        annual_income="0",
    ))
    assert res1["has_changes"] is True
    saved = ups.UserProfileService.get_profile(clerk_user_id=uid)
    assert saved is not None
    assert "household_size" not in saved
    assert saved["local_residence_outside"] is False
    assert saved["annual_income"] == "0"

    # Identical resubmission MUST NOT produce duplicate form_submissions audit logs
    res_dup = form_mod.save_form(form_mod.FormData(
        clerk_user_id=uid,
        email=email,
        full_name="Test Citizen",
        household_size=None,
        documents=None,
        local_residence_outside=False,
        annual_income="0",
    ))
    assert res_dup["has_changes"] is False
    assert res_dup["audit_id"] is None

    # Set household_size=4 & documents=['Aadhaar Card'], then explicitly clear both & verify Clear All = []
    form_mod.save_form(form_mod.FormData(
        clerk_user_id=uid,
        email=email,
        full_name="Test Citizen",
        household_size=4,
        documents=["Aadhaar Card"],
    ))
    form_mod.save_form(form_mod.FormData(
        clerk_user_id=uid,
        email=email,
        full_name="Test Citizen",
        household_size=None,
        documents=[],
    ))
    after_clear = ups.UserProfileService.get_profile(clerk_user_id=uid)
    assert "household_size" not in after_clear
    assert after_clear["documents"] == []

    # Partial update with documents=None on real MongoDB does not conflict
    upd = ups.UserProfileService.update_profile(ups.CitizenProfileUpdatePayload(
        clerk_user_id=uid,
        documents=None,
        annual_income=0,
    ))
    assert "documents" not in upd
    assert upd["annual_income"] == 0


def test_consent_withdrawal_masks_eligibility_checklist_milestones_and_notifications(monkeypatch):
    fake_profiles = InMemoryCollection()
    fake_submissions = InMemoryCollection()
    fake_schemes = InMemoryCollection()

    monkeypatch.setattr(ups, "profiles_collection", fake_profiles)
    monkeypatch.setattr(ups, "legacy_form_collection", fake_submissions)
    monkeypatch.setattr(form_mod, "collection", fake_submissions)
    monkeypatch.setattr(main, "form_collection", fake_submissions)
    monkeypatch.setattr(main, "schemes_collection", fake_schemes)

    quote = "Applicants belong to SC category with minimum 40% disability."
    fake_schemes.docs.append({
        "scheme_key": "sc_divyang_support",
        "name": "SC Divyang Support Scheme",
        "state": "All India",
        "published": True,
        "approval_status": "approved",
        "is_active": True,
        "published_at": datetime.now(timezone.utc) - timedelta(days=2),
        "content_hash": "h_sc",
        "data": {"title": "SC Divyang Support Scheme", "level": "Central", "categories": ["Social welfare"]},
        "structured_rules": {
            "scheme_key": "sc_divyang_support",
            "rule_version": 1,
            "approval_status": "approved",
            "application_end_date": (date.today() + timedelta(days=15)).isoformat(),
            "root_group": {
                "operator": "AND",
                "conditions": [
                    {
                        "rule_id": "r_cat",
                        "condition_type": "category",
                        "field_name": "social_category",
                        "description": "SC category",
                        "allowed_values": ["SC"],
                        "is_mandatory": True,
                        "is_clear": True,
                    },
                    {
                        "rule_id": "r_pwd",
                        "condition_type": "disability",
                        "field_name": "pwd_status",
                        "description": "Minimum 40% disability",
                        "min_value": 40.0,
                        "is_mandatory": True,
                        "is_clear": True,
                    },
                ],
            },
            "required_documents": [{"doc_name": "Caste Certificate", "mandatory_at_application": True}],
        },
        "citations": [{
            "scheme_key": "sc_divyang_support",
            "rule_version": 1,
            "state": "All India",
            "content_hash": "h_sc",
            "page_hash": "ph_sc",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "url": "https://socialjustice.gov.in/scheme",
            "title": "MSJE Notice",
            "authority": "MSJE",
            "reference": "S-1",
            "section": "1",
            "quote": quote,
            "rule_ids": ["r_cat", "r_pwd"],
            "documents": ["Caste Certificate"],
            "valid_until": (date.today() + timedelta(days=30)).isoformat(),
        }],
    })

    client = TestClient(main.app)
    headers = {"X-Guest-Token": uuid4().hex + uuid4().hex}
    assert client.post("/submit", headers=headers, json={
        "full_name": "Ravi",
        "state": "Madhya Pradesh",
        "social_category": "SC",
        "pwd_status": "Yes",
    }).status_code == 200
    assert client.put("/profiles/me", headers=headers, json={
        "disability_percentage": 60.0,
        "reminders_enabled": True,
        "scheme_answers": {"profile:sensitive_consent": True},
    }).status_code == 200

    # With consent=True -> eligible!
    check_on = client.post("/eligibility/check", headers=headers, json={"scheme_key": "sc_divyang_support"}).json()
    assert check_on["status"] == "eligible"

    # Simulate stale DB fields remaining while consent is explicitly withdrawn (interrupted partial sync or PUT)
    fake_profiles.docs[0]["scheme_answers"]["profile:sensitive_consent"] = False
    fake_profiles.docs[0]["social_category"] = "SC"
    fake_profiles.docs[0]["pwd_status"] = "Yes"
    fake_profiles.docs[0]["disability_percentage"] = 60.0
    fake_profiles.docs[0]["draft"] = {"social_category": "SC", "pwd_status": "Yes"}

    prof_after = client.get("/profile", headers=headers).json()
    assert "social_category" not in prof_after
    assert "disability_percentage" not in prof_after
    assert "social_category" not in (prof_after.get("draft") or {})

    eng_prof = ups.UserProfileService.to_engine_profile(fake_profiles.docs[0])
    assert eng_prof.social_category is None
    assert eng_prof.pwd_status is None
    assert eng_prof.disability_percentage is None

    check_off = client.post("/eligibility/check", headers=headers, json={"scheme_key": "sc_divyang_support"}).json()
    assert check_off["status"] == "needs_more_information"
    assert not check_off["passed_conditions"]
    recs_off = client.post("/eligibility/recommendations", headers=headers, json={"state": "All States"}).json()
    assert recs_off["summary"]["eligible_count"] == 0
    assert client.get("/documents/checklist", headers=headers).json()["documents"]


def test_income_payload_rejects_bool_negative_and_malformed_commas():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ups.CitizenProfileUpdatePayload(annual_income=True)
    with pytest.raises(ValidationError):
        ups.CitizenProfileUpdatePayload(annual_income=False)
    with pytest.raises(ValidationError):
        ups.CitizenProfileUpdatePayload(annual_income="1,2,3")
    with pytest.raises(ValidationError):
        ups.CitizenProfileUpdatePayload(annual_income=-500)

    # Zero & formatted Indian currency stay valid
    p_zero = ups.CitizenProfileUpdatePayload(annual_income=0)
    assert p_zero.annual_income == 0
    p_in = ups.CitizenProfileUpdatePayload(annual_income="₹2,50,000")
    assert ee.CitizenProfile(annual_income=p_in.annual_income).get_parsed_income() == 250000.0
    assert ee.CitizenProfile(annual_income="₹1,00,000 - ₹2,50,000").get_parsed_income() is None
    assert ee.CitizenProfile(annual_income="1,2,3").get_parsed_income() is None


def test_strict_exclusive_bounds_education_farmer_and_extractor():
    eng = ee.EligibilityEngine()

    # 1. Strict below 35 vs inclusive up to 35; strict above 18 vs at least 18
    strict_age = ee.StructuredRuleExtractor.extract_from_scheme(
        scheme_key="youth_strict",
        name="Youth Grant",
        state="All India",
        raw_eligibility="Applicants above 18 years and below 35 years.",
        raw_documents="",
    )
    age_rule = next(c for c in strict_age.root_group.conditions if c.condition_type == ee.ConditionType.AGE)
    assert age_rule.min_exclusive is True and age_rule.max_exclusive is True
    assert eng._evaluate_criterion(age_rule, ee.CitizenProfile(age=18))[0] == ee.EvaluationStatus.INELIGIBLE
    assert eng._evaluate_criterion(age_rule, ee.CitizenProfile(age=35))[0] == ee.EvaluationStatus.INELIGIBLE
    assert eng._evaluate_criterion(age_rule, ee.CitizenProfile(age=19))[0] == ee.EvaluationStatus.ELIGIBLE
    assert eng._evaluate_criterion(age_rule, ee.CitizenProfile(age=34))[0] == ee.EvaluationStatus.ELIGIBLE

    # 2. Education checks both education_course and study_level, keeping 'other' ambiguous
    edu_rule = ee.Criterion(
        rule_id="r_edu",
        condition_type=ee.ConditionType.EDUCATION,
        field_name="education_course",
        description="Undergraduate student",
        allowed_values=["Undergraduate"],
    )
    assert eng._evaluate_criterion(edu_rule, ee.CitizenProfile(study_level="Undergraduate", education_course="B.Tech"))[0] == ee.EvaluationStatus.ELIGIBLE
    assert eng._evaluate_criterion(edu_rule, ee.CitizenProfile(study_level="Other"))[0] == ee.EvaluationStatus.NEEDS_MORE_INFORMATION

    # 3. Farmer land ownership is NEVER assumed when absent
    land_rule = ee.Criterion(
        rule_id="r_land",
        condition_type=ee.ConditionType.CUSTOM,
        field_name="farmer_land_status",
        description="Landowner farmer",
        allowed_values=["Own Agricultural Land"],
    )
    assert eng._evaluate_criterion(land_rule, ee.CitizenProfile(occupation="Farmer"))[0] == ee.EvaluationStatus.NEEDS_MORE_INFORMATION


def test_local_ai_intent_abstention_scheme_isolation_and_versioned_cache():
    evidence.clear_evidence_cache()
    farmer_quotes = [
        {
            "scheme_key": "pm_kisan",
            "rule_version": 1,
            "title": "PM-KISAN",
            "section": "Benefits & Farmers",
            "quote": "Eligible farmer households receive Rs 6,000 per year assistance for agriculture.",
            "authority": "MoA",
            "reference": "PMK-1",
            "url": "https://pmkisan.gov.in/",
            "retrieved_at": "2026-12-18",
        }
    ]
    # Reproduced bug fix: "What is the deadline for farmers?" MUST abstain instead of returning benefits!
    dl_res = evidence.answer("What is the deadline for farmers?", farmer_quotes, scheme_key="pm_kisan", rule_version=1)
    assert dl_res["mode"] == "unavailable" and dl_res["answer"] is None and dl_res["intent"] == "deadline"

    # Cross-scheme isolation rejects passages belonging to a different scheme_key
    wrong = evidence.answer("How much aid do farmers get?", farmer_quotes, scheme_key="other_scheme", rule_version=1)
    assert wrong["mode"] == "unavailable" and wrong["answer"] is None

    # Rule-version cache updates cleanly when rule_version increments
    v1 = evidence.answer("How much aid do farmers get?", farmer_quotes, scheme_key="pm_kisan", rule_version=1)
    assert v1["answer"] == farmer_quotes[0]["quote"]
    updated_quotes = [{**farmer_quotes[0], "rule_version": 2, "quote": "Eligible farmer households receive Rs 8,000 per year assistance."}]
    v2 = evidence.answer("How much aid do farmers get?", updated_quotes, scheme_key="pm_kisan", rule_version=2)
    assert "8,000" in (v2["answer"] or "")


def test_candidate_rules_batch_and_ai_eval_suite():
    import json
    from pathlib import Path
    import eval_local_ai

    batch_path = Path(__file__).with_name("candidate_rules_batch.json")
    candidates = json.loads(batch_path.read_text(encoding="utf-8"))
    assert len(candidates) >= 10
    eng = ee.EligibilityEngine()

    states_seen = set()
    for entry in candidates:
        assert entry["approval_status"] == "pending_review"
        assert entry["review_status"] == "pending_human_review"
        assert evidence.official(entry["source_url"])
        states_seen.add(entry["state"])

        rules = ee.StructuredSchemeRules.model_validate(entry["structured_rules"])
        assert rules.approval_status == ee.ApprovalStatus.PENDING_REVIEW
        assert rules.rule_version == 1

        passages = [evidence.Passage.model_validate(p) for p in entry["evidence"]]
        evidence.validate_coverage(rules, passages)

        # Temporarily approve in memory ONLY to exercise deterministic boundary cases
        approved_rules = rules.model_copy(update={"approval_status": ee.ApprovalStatus.APPROVED})
        for case in entry["boundary_tests"]:
            res = eng.evaluate(approved_rules, ee.CitizenProfile(**case["profile"]))
            assert res.status.value == case["expected_status"], (
                f"{entry['scheme_key']} boundary failed: {case['note']}"
            )

    assert {"Central", "Madhya Pradesh", "Rajasthan"}.issubset(states_seen)

    report = eval_local_ai.run_evaluation()
    assert report["total_cases"] >= 60
    assert report["improved"]["overall_accuracy"] >= 0.90
    assert report["improved"]["abstention_rate"] >= 0.90
    assert report["improved"]["overall_accuracy"] > report["baseline"]["overall_accuracy"]
