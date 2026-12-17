import os
import re
from datetime import date, datetime, timezone
from typing import Literal
from collections import defaultdict, deque
from time import monotonic
from threading import Lock
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from database import client, db
from evidence import Passage, collect, guidance, answer, verified, official, criteria
from auth_security import require_owner, require_reviewer
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError, PyMongoError

from form import FormData, collection as form_collection, save_form
from eligibility_engine import (
    ApprovalStatus,
    ApplicationStatus,
    CitizenProfile,
    EligibilityEngine,
    EvaluationStatus,
    StructuredRuleExtractor,
    StructuredSchemeRules,
)
from user_profile_service import (
    UserProfileService,
    UserSyncPayload,
    CitizenProfileUpdatePayload,
)
from auth_security import (
    ClerkUser,
    get_current_clerk_user,
    get_optional_clerk_user,
)

schemes_collection = db[os.getenv("SCHEMES_COLLECTION", "schemes")]

app = FastAPI(title="SchemeSathi API & Eligibility Engine")

_requests = defaultdict(deque)
_rate_lock = Lock()


@app.middleware("http")
async def limit_expensive_requests(request: Request, call_next):
    path = request.url.path
    if request.method == "POST" and (path.endswith("/ask") or path.endswith("/review")
                                     or path in ("/eligibility/recommendations", "/documents/preview")):
        key = (request.client.host if request.client else "local", path.rsplit("/", 1)[-1])
        now = monotonic()
        with _rate_lock:
            recent = _requests[key]
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= int(os.getenv("GUIDANCE_REQUESTS_PER_MINUTE", "30")):
                return JSONResponse({"detail": "Please retry in a minute."}, status_code=429)
            recent.append(now)
            if len(_requests) > 2000:
                for address in list(_requests):
                    if _requests[address][-1] <= now - 60:
                        del _requests[address]
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://127.0.0.1:8080,http://localhost:8080").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Profile Helpers ─────────────────────────────────────────────────────────
@app.exception_handler(PyMongoError)
async def database_error(request, exc):
    return JSONResponse({"detail": "Database unavailable. Please retry."}, status_code=503)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Check the submitted fields."}, status_code=422)


@app.get("/health/database")
def check_database():
    client.admin.command("ping")
    return {"status": "ok"}


def public_data(doc, supported=True):
    data = doc.get("data", {})
    fields = ["kind", "title", "categories", "tags", "level", "ministry"]
    if supported:
        fields.extend(["description", "benefits", "eligibility", "documents_required",
                       "application_mode", "application_process", "exclusions"])
    result = {k: data[k] for k in fields if k in data}
    for key in ("url", "official_link", "apply_link"):
        if supported and official(data.get(key)):
            result[key] = data[key]
    result["apply_links"] = [url for url in data.get("apply_links") or []
                             if supported and isinstance(url, str) and official(url)]
    return result


def catalogue_record(doc):
    current = bool(verified(doc, _get_scheme_rules_from_doc(doc)))
    doc["data"] = public_data(doc, current)
    doc["evidence_available"] = current
    if not current or not official(doc.get("source_url")):
        doc["source_url"] = None
    for name in ("structured_rules", "content_hash", "evidence_conflict", "evidence_unavailable", "citations"):
        doc.pop(name, None)
    return doc


def public_filter():
    return {"published": True, "approval_status": "approved", "is_active": {"$ne": False},
            "$and": [{"$or": [{"official_expiry_date": None},
                               {"official_expiry_date": {"$gte": date.today().isoformat()}}]}]}


def lookup(key):
    doc = schemes_collection.find_one({**public_filter(), "scheme_key": key}, {"_id": 0, "history": 0})
    if not doc:
        raise HTTPException(404, "Published scheme not found")
    return doc


def _build_citizen_profile(req, user):
    if req.profile:
        profile = req.profile.model_copy(deep=True)
    elif user:
        saved = UserProfileService.get_profile(clerk_user_id=user.clerk_user_id) or {}
        profile = UserProfileService.to_engine_profile(saved)
    elif req.email or req.clerk_user_id:
        raise HTTPException(401, "Profile access requires a session")
    else:
        profile = CitizenProfile()
    for field, value in (req.answers or {}).items():
        # Flutter sends both the rule ID and the requested field. A rule named
        # "age" can request a full date of birth, which is not an integer age.
        if field == "age" and "dob" in req.answers and req.answers["dob"] == value:
            continue
        if field in {"age", "dob", "state", "gender", "occupation", "annual_income",
                     "social_category", "community", "disability_percentage", "pwd_status",
                     "education_course", "household_size"}:
            try:
                profile = CitizenProfile.model_validate({**profile.model_dump(), field: value})
            except ValueError:
                raise HTTPException(422, "Invalid answer")
    profile.scheme_answers.update(req.answers or {})
    return profile


def _get_scheme_rules_from_doc(doc: Dict[str, Any]) -> StructuredSchemeRules:
    """Load StructuredSchemeRules from Mongo doc or synthesize with extractor."""
    if "structured_rules" in doc and isinstance(doc["structured_rules"], dict):
        try:
            return StructuredSchemeRules.model_validate(doc["structured_rules"])
        except Exception:
            pass

    # Extract on-the-fly from raw fields
    data = doc.get("data") or {}
    raw_elig = (
        data.get("eligibility")
        or data.get("Eligibility Criteria")
        or data.get("Eligibility (General)")
        or doc.get("original_eligibility_text")
        or ""
    )
    raw_docs = (
        data.get("documents_required")
        or data.get("Documents Required")
        or doc.get("original_documents_text")
        or ""
    )
    source_url = doc.get("source_url") or data.get("official_link") or data.get("url")
    scheme_key = doc.get("scheme_key") or data.get("slug") or str(doc.get("_id", "unknown"))
    name = doc.get("name") or data.get("title") or "Scheme"
    state = doc.get("state") or data.get("state")

    rules = StructuredRuleExtractor.extract_from_scheme(
        scheme_key=scheme_key,
        name=name,
        state=state,
        raw_eligibility=raw_elig,
        raw_documents=raw_docs,
        source_url=source_url,
        auto_approve=False,
    )
    return rules


# ── Health ──────────────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "SchemeSathi API & Eligibility Engine",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ── Citizen form submission & Profile Management ────────────────────────────
@app.post("/users/sync")
def sync_clerk_user(payload: UserSyncPayload, user: ClerkUser = Depends(get_current_clerk_user)):
    payload.clerk_user_id = user.clerk_user_id
    payload.email = user.email
    return UserProfileService.sync_clerk_user(payload)


@app.get("/profiles/me")
def get_current_profile(user: ClerkUser = Depends(require_owner)):
    profile = UserProfileService.get_profile(clerk_user_id=user.clerk_user_id)
    if not profile:
        raise HTTPException(404, "Profile not found")
    return profile


@app.put("/profiles/me")
def update_current_profile(payload: CitizenProfileUpdatePayload, user: ClerkUser = Depends(require_owner)):
    payload.clerk_user_id = user.clerk_user_id
    payload.email = user.email
    try:
        return UserProfileService.update_profile(payload)
    except ValueError:
        raise HTTPException(422, "Check profile fields and reminder dates")


@app.post("/submit")
def submit_form(data: FormData, user: ClerkUser = Depends(require_owner)):
    data.clerk_user_id = user.clerk_user_id
    data.email = user.email
    return save_form(data)


@app.get("/profile")
def get_user_profile(user: ClerkUser = Depends(require_owner)):
    doc = UserProfileService.get_profile(clerk_user_id=user.clerk_user_id)
    return {**(doc or {}), "exists": bool(doc and (doc.get("submitted") or doc.get("dob")))}


@app.get("/submissions")
def my_submissions(limit: int = Query(10, ge=1, le=50), user: ClerkUser = Depends(require_owner)):
    return list(form_collection.find({"clerk_user_id": user.clerk_user_id}, {"_id": 0})
                .sort("submitted_at", -1).limit(limit))


@app.get("/schemes/categories")
def categories():
    return {"categories": sorted(x for x in schemes_collection.distinct("data.categories", public_filter())
                                 if isinstance(x, str) and x.strip())}


@app.get("/schemes")
def get_schemes(
    state: str = Query(None, description="Filter by state name (case-insensitive)"),
    q: Optional[str] = Query(None, max_length=100, description="Search keyword across title, name, and tags"),
    category: Optional[str] = Query(None, max_length=100, description="Filter by sector / category"),
    level: Optional[str] = Query(None, max_length=50, description="Filter by level: Central or State"),
    limit: int = Query(500, ge=1, le=10000),
    skip: int = Query(0, ge=0),
):
    """
    Return schemes from the 'schemes' collection.
    Includes scheme_key, active/application state, and source url.
    Supports secure regex search across name, data.title, and data.tags,
    as well as state, category, and level filtering.
    """
    try:
        query_clauses = [public_filter()]

        # 1. State filter: if a citizen selects their state, include their state's schemes
        # PLUS nationwide Central schemes so central benefits are never hidden!
        if state and state.strip().lower() != "all states" and state.strip().lower() != "all":
            escaped_state = re.escape(state.strip())
            central_regex = re.compile(r"^(all\s*india|national|central)$", re.IGNORECASE)
            query_clauses.append({
                "$or": [
                    {"state": re.compile(f"^{escaped_state}$", re.IGNORECASE)},
                    {"state": central_regex},
                    {"data.level": re.compile(r"^central", re.IGNORECASE)},
                ]
            })

        # 2. Category filter
        if category and category.strip().lower() != "all":
            escaped_cat = re.escape(category.strip())
            cat_regex = re.compile(escaped_cat, re.IGNORECASE)
            query_clauses.append({
                "$or": [
                    {"data.categories": cat_regex},
                    {"data.tags": cat_regex},
                ]
            })

        # 3. Level filter
        if level and level.strip().lower() != "all" and "eligible" not in level.strip().lower():
            lvl = level.strip().lower()
            if lvl == "central":
                query_clauses.append({
                    "$or": [
                        {"data.level": re.compile(r"^central$", re.IGNORECASE)},
                        {"state": re.compile(r"^central$", re.IGNORECASE)},
                    ]
                })
            elif lvl == "state":
                query_clauses.append({
                    "$or": [
                        {"data.level": re.compile(r"^state", re.IGNORECASE)},
                        {"state": {"$nin": ["Central", "central", "All India", "National"]}},
                    ]
                })

        # 4. Search query tokens: split on whitespace, hyphen, underscore, slash, parenthesis
        if q and q.strip():
            clean_q = q.strip()[:100]
            tokens = [re.escape(t) for t in re.split(r"[\s\-_/()]+", clean_q) if t][:5]
            for t in tokens:
                r = re.compile(t, re.IGNORECASE)
                query_clauses.append({
                    "$or": [
                        {"name": r},
                        {"data.title": r},
                        {"data.tags": r},
                        {"data.description": r},
                        {"data.ministry": r},
                    ]
                })

        query: Dict[str, Any] = {"$and": query_clauses} if query_clauses else {}

        cursor = (
            schemes_collection.find(
                query,
                {
                    "_id": 0,
                    "scheme_key": 1,
                    "name": 1,
                    "state": 1,
                    "source_url": 1,
                    "is_active": 1,
                    "application_status": 1,
                    "official_expiry_date": 1,
                    "approval_status": 1,
                    "data.kind": 1,
                    "data.title": 1,
                    "data.description": 1,
                    "data.ministry": 1,
                    "data.level": 1,
                    "data.categories": 1,
                    "data.tags": 1,
                    "data.benefits": 1,
                    "data.url": 1,
                    "data.eligibility": 1,
                    "data.documents_required": 1,
                    "data.official_link": 1,
                    "data.application_mode": 1,
                    "data.application_process": 1,
                    "data.apply_link": 1,
                    "data.apply_links": 1,
                    "data.exclusions": 1,
                    "structured_rules": 1, "citations": 1, "published": 1, "content_hash": 1,
                    "evidence_unavailable": 1, "evidence_conflict": 1,
                },
            )
            .sort([("state", 1), ("name", 1)])
            .skip(skip)
            .limit(limit)
        )
        return {"schemes": [catalogue_record(doc) for doc in cursor]}
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None


@app.get("/schemes/latest")
def get_latest_schemes(
    state: Optional[str] = Query(None, description="Optional state filter"),
    limit: int = Query(10, ge=1, le=50),
):
    """
    Return the newest / latest schemes added to the platform, sorted by latest insertion (_id descending).
    Optionally prioritized by citizen state or Central/All India level.
    """
    try:
        query: Dict[str, Any] = public_filter()
        if state and state.strip().lower() != "all states" and state.strip().lower() != "all":
            escaped = re.escape(state.strip())
            query["$or"] = [
                {"state": re.compile(f"^{escaped}$", re.IGNORECASE)},
                {"state": re.compile(r"^(all\s*india|national|central)$", re.IGNORECASE)},
                {"data.level": re.compile(r"central", re.IGNORECASE)},
            ]

        # Fetch more candidates to ensure we return `limit` distinct schemes
        fetch_limit = min(limit * 4, 150)
        cursor = (
            schemes_collection.find(
                query,
                {
                    "_id": 1,
                    "scheme_key": 1,
                    "name": 1,
                    "state": 1,
                    "source_url": 1,
                    "is_active": 1,
                    "application_status": 1,
                    "official_expiry_date": 1,
                    "approval_status": 1,
                    "created_at": 1,
                    "updated_at": 1,
                    "structured_rules": 1, "citations": 1, "published": 1, "content_hash": 1,
                    "evidence_unavailable": 1, "evidence_conflict": 1,
                    "data.kind": 1,
                    "data.title": 1,
                    "data.description": 1,
                    "data.ministry": 1,
                    "data.level": 1,
                    "data.categories": 1,
                    "data.tags": 1,
                    "data.benefits": 1,
                    "data.url": 1,
                    "data.eligibility": 1,
                    "data.documents_required": 1,
                    "data.official_link": 1,
                    "data.application_mode": 1,
                    "data.application_process": 1,
                    "data.apply_link": 1,
                    "data.apply_links": 1,
                },
            )
            .sort([("published_at", -1), ("_id", -1)])
            .limit(fetch_limit)
        )

        results = []
        seen_titles = set()
        for doc in cursor:
            # Deduplicate by normalized scheme title so central schemes duplicated across states only appear once
            title = (doc.get("data", {}).get("title") or doc.get("name") or "").strip().lower()
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)

            # Format object id and generation time
            gen_time = getattr(doc["_id"], "generation_time", None)
            doc["_id"] = str(doc["_id"])
            doc["created_at"] = doc.get("created_at") or gen_time
            if isinstance(doc["created_at"], datetime):
                doc["created_at"] = doc["created_at"].isoformat()
            if isinstance(doc.get("updated_at"), datetime):
                doc["updated_at"] = doc["updated_at"].isoformat()
            doc["is_new"] = True
            results.append(catalogue_record(doc))
            if len(results) >= limit:
                break

        return {"schemes": results, "count": len(results)}
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None


@app.get("/schemes/states")
def list_states():
    """Return the list of all states that have schemes stored in the database."""
    try:
        states = schemes_collection.distinct("state", public_filter())
        return {"states": sorted(x for x in states if isinstance(x, str) and x.strip())}
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None


@app.get("/schemes/count")
def count_schemes(
    state: str = Query(None),
    q: Optional[str] = Query(None, max_length=100),
    category: Optional[str] = Query(None, max_length=100),
    level: Optional[str] = Query(None, max_length=50),
):
    """Return the total number of schemes, optionally filtered by state, query, category, and level."""
    try:
        query_clauses = [public_filter()]

        if state and state.strip().lower() != "all states" and state.strip().lower() != "all":
            escaped_state = re.escape(state.strip())
            central_regex = re.compile(r"^(all\s*india|national|central)$", re.IGNORECASE)
            query_clauses.append({
                "$or": [
                    {"state": re.compile(f"^{escaped_state}$", re.IGNORECASE)},
                    {"state": central_regex},
                    {"data.level": re.compile(r"^central", re.IGNORECASE)},
                ]
            })

        if category and category.strip().lower() != "all":
            escaped_cat = re.escape(category.strip())
            cat_regex = re.compile(escaped_cat, re.IGNORECASE)
            query_clauses.append({
                "$or": [
                    {"data.categories": cat_regex},
                    {"data.tags": cat_regex},
                ]
            })

        if level and level.strip().lower() != "all" and "eligible" not in level.strip().lower():
            lvl = level.strip().lower()
            if lvl == "central":
                query_clauses.append({
                    "$or": [
                        {"data.level": re.compile(r"^central$", re.IGNORECASE)},
                        {"state": re.compile(r"^central$", re.IGNORECASE)},
                    ]
                })
            elif lvl == "state":
                query_clauses.append({
                    "$or": [
                        {"data.level": re.compile(r"^state", re.IGNORECASE)},
                        {"state": {"$nin": ["Central", "central", "All India", "National"]}},
                    ]
                })

        if q and q.strip():
            clean_q = q.strip()[:100]
            tokens = [re.escape(t) for t in re.split(r"[\s\-_/()]+", clean_q) if t][:5]
            for t in tokens:
                r = re.compile(t, re.IGNORECASE)
                query_clauses.append({
                    "$or": [
                        {"name": r},
                        {"data.title": r},
                        {"data.tags": r},
                        {"data.description": r},
                        {"data.ministry": r},
                    ]
                })

        query: Dict[str, Any] = {"$and": query_clauses} if query_clauses else {}
        return {"count": schemes_collection.count_documents(query)}
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None


# ── Structured Eligibility Rules & Citizen Matching Endpoints ───────────────

class SingleSchemeCheckRequest(BaseModel):
    scheme_key: str
    clerk_user_id: Optional[str] = None
    email: Optional[str] = None
    profile: Optional[CitizenProfile] = None
    answers: Optional[Dict[str, Any]] = Field(default_factory=dict)
    allow_unapproved: bool = False


class RecommendationsRequest(BaseModel):
    clerk_user_id: Optional[str] = None
    email: Optional[str] = None
    profile: Optional[CitizenProfile] = None
    answers: Optional[Dict[str, Any]] = Field(default_factory=dict)
    state: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=500)
    allow_unapproved: bool = False


class AdminReviewRequest(BaseModel):
    action: Literal["approve", "reject", "needs_admin_review", "update", "withdraw"]
    evidence: list[Passage] = Field(default_factory=list, max_length=50)
    admin_name: str = Field(default="Admin")
    notes: Optional[str] = None
    official_expiry_date: Optional[str] = None  # YYYY-MM-DD
    application_status: Optional[str] = None    # "open", "closed", "upcoming", "always_open"
    structured_rules: Optional[Dict[str, Any]] = None


@app.post("/eligibility/check")
def check_single_scheme_eligibility(
    req: SingleSchemeCheckRequest,
    current_user: Optional[ClerkUser] = Depends(get_optional_clerk_user),
):
    """
    Check eligibility of a citizen for a single scheme by scheme_key.
    Returns structured results including passed/failed conditions,
    missing info with scheme-specific questions, document checklist, and status.
    Derives clerk_user_id securely from verified session token if provided.
    """
    try:
        doc = lookup(req.scheme_key)
        profile = _build_citizen_profile(req, current_user)
        rules = _get_scheme_rules_from_doc(doc)
        result = guidance(doc, rules, profile)
        result["scheme_title"] = doc.get("name") or doc.get("data", {}).get("title") or req.scheme_key
        return result
    except PyMongoError:
        raise


@app.post("/eligibility/recommendations")
def get_personalized_recommendations(
    req: RecommendationsRequest,
    current_user: Optional[ClerkUser] = Depends(get_optional_clerk_user),
):
    """
    Evaluates citizen profile against schemes in the database.
    Categorizes results into:
      - 'eligible': citizen satisfies conditions (ranked by match_percentage)
      - 'needs_more_information': citizen missing fields, includes scheme-specific questions
      - 'application_closed': citizen is qualified, but application window is closed/upcoming
      - 'ineligible': conditions not met
    Derives identity securely from verified session token if provided.
    """
    try:
        profile = _build_citizen_profile(req, current_user)
        state_to_query = req.state or profile.state

        query: Dict[str, Any] = public_filter()
        if state_to_query and state_to_query.strip().lower() != "all states":
            escaped = re.escape(state_to_query.strip())
            # Match state or Central / All India
            query["$or"] = [
                {"state": re.compile(f"^{escaped}$", re.IGNORECASE)},
                {"state": re.compile(r"^(all\s*india|national|central)$", re.IGNORECASE)},
                {"data.level": re.compile(r"central", re.IGNORECASE)},
            ]

        docs = schemes_collection.find(query, {"history": 0})

        eligible_list: List[Dict[str, Any]] = []
        needs_more_info_list: List[Dict[str, Any]] = []
        application_closed_list: List[Dict[str, Any]] = []
        ineligible_list: List[Dict[str, Any]] = []

        for doc in docs:
            scheme_rules = _get_scheme_rules_from_doc(doc)
            res_dict = guidance(doc, scheme_rules, profile)
            title = doc.get("data", {}).get("title") or doc.get("name") or scheme_rules.scheme_key
            res_dict["scheme_title"] = res_dict["name"] = res_dict["title"] = title
            res_dict["category"] = (
                doc.get("data", {}).get("categories")
                or doc.get("data", {}).get("category")
                or "General"
            )
            res_dict["benefits"] = doc.get("data", {}).get("benefits") or ""
            res_dict["description"] = doc.get("data", {}).get("description") or ""
            res_dict["level"] = doc.get("data", {}).get("level") or ""
            res_dict["state"] = doc.get("state") or doc.get("data", {}).get("state")
            res_dict["tags"] = doc.get("data", {}).get("tags") or []
            data = public_data(doc, bool(res_dict["citations"]))
            res_dict["data"] = data
            res_dict["official_link"] = res_dict["source_url"]
            for key in ("apply_link", "apply_links", "application_process", "application_mode",
                        "documents_required", "eligibility", "benefits", "description"):
                res_dict[key] = data.get(key)

            if res_dict["status"] == EvaluationStatus.ELIGIBLE:
                if not res_dict["is_application_open"]:
                    application_closed_list.append(res_dict)
                else:
                    eligible_list.append(res_dict)
            elif res_dict["status"] == EvaluationStatus.NEEDS_MORE_INFORMATION:
                needs_more_info_list.append(res_dict)
            else:
                ineligible_list.append(res_dict)

        # Sort eligible schemes by relevance score:
        # Prioritize schemes matching the user's specific occupation / demographic context
        user_occ = (profile.occupation or "").lower()

        def _relevance_sort_key(item: Dict[str, Any]) -> tuple:
            title = (item.get("scheme_title") or "").lower()
            cat = str(item.get("category") or "").lower()
            desc = (item.get("description") or "").lower()
            
            # Occupation relevance boost
            occ_boost = 0
            if "student" in user_occ:
                if any(k in title or k in cat or k in desc for k in ["scholarship", "education", "student", "shiksha", "chatravriti", "chhatravritti"]):
                    occ_boost = 2
                elif any(k in title or k in cat for k in ["agriculture", "gau", "krshak", "farmer"]):
                    occ_boost = -1  # Deprioritize agricultural schemes for students
            elif "farmer" in user_occ:
                if any(k in title or k in cat or k in desc for k in ["kisan", "farmer", "agriculture", "krishi", "krshak", "gau"]):
                    occ_boost = 2
            
            # Match percentage primary, then occupation relevance
            return (item.get("match_percentage", 0), occ_boost)

        eligible_list.sort(key=_relevance_sort_key, reverse=True)
        needs_more_info_list.sort(key=_relevance_sort_key, reverse=True)

        total = sum(map(len, (eligible_list, needs_more_info_list, application_closed_list, ineligible_list)))
        return {
            "summary": {
                "total_evaluated": total,
                "eligible_count": len(eligible_list),
                "needs_more_info_count": len(needs_more_info_list),
                "application_closed_count": len(application_closed_list),
                "ineligible_count": len(ineligible_list),
            },
            "citizen": {
                "full_name": profile.full_name,
                "state": profile.state,
                "occupation": profile.occupation,
                "calculated_age": profile.calculate_age(),
            },
            "eligible": eligible_list[:req.limit],
            "needs_more_information": needs_more_info_list[:req.limit],
            "application_closed": application_closed_list[:req.limit],
            "ineligible": ineligible_list[:req.limit],
        }
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None


class CatalogueCandidate(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}
    kind: Literal["scheme", "document_service"]
    title: str = Field(min_length=2, max_length=300)
    state: str = Field(min_length=2, max_length=100)
    level: Literal["Central", "State"]
    categories: list[str] = Field(min_length=1, max_length=20)
    url: str = Field(max_length=2048)
    apply_link: str | None = Field(None, max_length=2048)
    description: str = Field(min_length=1, max_length=5000)
    eligibility: str = Field(min_length=1, max_length=10000)
    documents_required: str = Field(default="", max_length=5000)
    application_process: str = Field(default="", max_length=5000)
    benefits: str = Field(default="", max_length=5000)


@app.post("/admin/schemes/candidates", status_code=201)
def add_candidate(body: CatalogueCandidate, reviewer: ClerkUser = Depends(require_reviewer)):
    """Submit a source for review without giving it public visibility."""
    from scheme_updater_worker import build_scheme_doc
    if not official(body.url) or (body.apply_link is not None and not official(body.apply_link)):
        raise HTTPException(422, "Provide direct official URLs")
    if any(not category or len(category) > 100 for category in body.categories):
        raise HTTPException(422, "Check category names")
    candidate = build_scheme_doc(body.state, body.model_dump(exclude_none=True))
    if not candidate:
        raise HTTPException(422, "Invalid catalogue entry")
    now = datetime.now(timezone.utc)
    doc = dict(scheme_key=candidate.key, data=candidate.data, state=body.state,
               name=body.title, content_hash=candidate.content_hash, source_url=body.url,
               submitted_by=reviewer.clerk_user_id, published=False, revision=0,
               approval_status="pending_review", created_at=now, updated_at=now, last_seen_at=now)
    doc["structured_rules"] = _get_scheme_rules_from_doc(doc).model_dump(mode="json")
    try:
        result = schemes_collection.update_one({"scheme_key": candidate.key},
                                                {"$setOnInsert": {"_id": candidate.key, **doc}}, upsert=True)
    except DuplicateKeyError:
        raise HTTPException(409, "Candidate already exists") from None
    if result.matched_count:
        raise HTTPException(409, "Candidate already exists")
    return {"scheme_key": candidate.key, "published": False}


@app.get("/admin/schemes/pending-review", dependencies=[Depends(require_reviewer)])
def list_pending_review_schemes(
    limit: int = Query(50, ge=1, le=500),
    skip: int = Query(0, ge=0),
):
    """
    List schemes that require admin review (unapproved rules, unclear conditions,
    or extraction warnings).
    """
    try:
        query = {
            "$or": [
                {"approval_status": {"$in": ["pending_review", "needs_admin_review"]}},
                {"published": {"$exists": False}, "approval_status": {"$ne": "rejected"}},
                {"published": True, "evidence_unavailable": True},
                {"published": True, "evidence_conflict": True},
                {"published": True, "citations.valid_until": {"$lt": date.today().isoformat()}},
                {"structured_rules.approval_status": {"$in": ["pending_review", "needs_admin_review"]}},
            ]
        }
        cursor = (
            schemes_collection.find(
                query,
                {
                    "_id": 0,
                    "scheme_key": 1,
                    "name": 1,
                    "state": 1,
                    "approval_status": 1,
                    "structured_rules": 1,
                    "content_hash": 1,
                    "source_url": 1,
                    "original_eligibility_text": 1,
                    "data.kind": 1,
                    "data.title": 1,
                    "data.benefits": 1,
                    "data.eligibility": 1,
                    "data.documents_required": 1,
                },
            )
            .skip(skip)
            .limit(limit)
        )
        items = list(cursor)
        return {
            "total_pending": schemes_collection.count_documents(query),
            "schemes": items,
        }
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None


@app.post("/admin/schemes/seed-rules", dependencies=[Depends(require_reviewer)])
def seed_structured_rules(limit: int = Query(200, ge=1, le=2000)):
    """
    Batch extract and populate structured eligibility rules for schemes in MongoDB
    that do not yet have structured rules.
    """
    try:
        query = {"structured_rules": {"$exists": False}}
        cursor = schemes_collection.find(query).limit(limit)
        docs = list(cursor)

        updated_count = 0
        ops: List[UpdateOne] = []

        for doc in docs:
            rules = _get_scheme_rules_from_doc(doc)
            ops.append(
                UpdateOne(
                    {"_id": doc["_id"], "structured_rules": {"$exists": False}},
                    {
                        "$set": {
                            "structured_rules": rules.model_dump(mode="json"),
                            "original_eligibility_text": rules.original_eligibility_text,
                            "original_documents_text": rules.original_documents_text,
                            "approval_status": rules.approval_status.value,
                            "published": False,
                            "application_status": rules.application_status.value,
                            "last_seen_at": datetime.now(timezone.utc),
                        }
                    },
                )
            )

        if ops:
            res = schemes_collection.bulk_write(ops, ordered=False)
            updated_count = res.modified_count

        return {
            "status": "success",
            "schemes_processed": len(docs),
            "schemes_updated": updated_count,
        }
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Database unavailable. Please retry.") from None

@app.post("/admin/schemes/{scheme_key}/review")
def review(scheme_key: str, body: AdminReviewRequest, reviewer: ClerkUser = Depends(require_reviewer)):
    doc = schemes_collection.find_one({"scheme_key": scheme_key})
    if not doc:
        raise HTTPException(404, "Scheme not found")
    fields, event = prepare_review(doc, body, reviewer.clerk_user_id)
    return save_review(doc, fields, event)


def prepare_review(doc, body: AdminReviewRequest, actor: str):
    """Validate the decision against its exact source snapshot before changing MongoDB."""
    scheme_key = doc["scheme_key"]
    now = datetime.now(timezone.utc)
    try:
        rules = (StructuredSchemeRules.model_validate(body.structured_rules)
                 if body.structured_rules else _get_scheme_rules_from_doc(doc))
        if rules.scheme_key != scheme_key:
            raise ValueError("Wrong scheme")
        version = doc.get("revision", 0) + 1
        rules.rule_version = version
        rules.approval_status = {"approve": ApprovalStatus.APPROVED, "reject": ApprovalStatus.REJECTED,
                                 "withdraw": ApprovalStatus.REJECTED}.get(body.action, ApprovalStatus.NEEDS_ADMIN_REVIEW)
        approved = body.action == "approve"
        rules.approved_at = now if approved else None
        rules.approved_by = actor if approved else None
        rules.approval_notes = body.notes
        rules.is_active = body.action != "withdraw"
        if body.application_status:
            rules.application_status = ApplicationStatus(body.application_status)
        if body.official_expiry_date:
            rules.official_expiry_date = body.official_expiry_date
        for day in (rules.application_start_date, rules.application_end_date, rules.official_expiry_date):
            if day:
                date.fromisoformat(day)
        if rules.application_start_date and rules.application_end_date and rules.application_start_date > rules.application_end_date:
            raise ValueError("Invalid application period")
        rules.expiry_verified = bool(approved and rules.official_expiry_date)
        citations = collect(doc, rules, body.evidence) if approved else []
        if approved:
            rules.source_url = citations[0]["url"]
            rules.last_verified_at = now
    except Exception:
        raise HTTPException(422, "Review failed. Check rule IDs, dates, sources, versions and exact quotations.") from None

    event = {"action": body.action, "reviewer": actor, "at": now,
             "revision": version, "structured_rules": rules.model_dump(mode="json"), "citations": citations}
    fields = {"approval_status": rules.approval_status.value, "structured_rules": event["structured_rules"],
              "revision": version, "published": approved, "citations": citations,
              "is_active": rules.is_active, "application_status": rules.application_status.value,
              "official_expiry_date": rules.official_expiry_date, "updated_at": now,
              "evidence_conflict": False, "evidence_unavailable": False}
    if approved:
        fields.update(source_url=rules.source_url, published_at=now, last_verified_at=now)
    return fields, event


def save_review(doc, fields, event):
    # Compare-and-set guards against a scraper refresh or concurrent review during retrieval.
    result = schemes_collection.update_one(
        {"_id": doc["_id"], "revision": doc.get("revision"), "content_hash": doc.get("content_hash")},
        {"$set": fields, "$push": {"history": event}})
    if not result.matched_count:
        raise HTTPException(409, "Scheme changed during review. Review the current version.")
    return {"status": "success", "scheme_key": doc["scheme_key"], "revision": fields["revision"],
            "published": fields["published"]}


@app.get("/schemes/{scheme_key}/rules")
def scheme_rules(scheme_key: str):
    doc = lookup(scheme_key)
    rules = _get_scheme_rules_from_doc(doc)
    if not verified(doc, rules):
        raise HTTPException(409, "Current reviewed evidence unavailable")
    return rules.model_dump(mode="json", exclude={"approved_by", "approval_notes", "extraction_metadata"})


@app.get("/schemes/{scheme_key}")
def details(scheme_key: str):
    doc = lookup(scheme_key)
    rules = _get_scheme_rules_from_doc(doc)
    citations = verified(doc, rules)
    data = doc.get("data", {})
    links = [url for url in [data.get("apply_link"), *(data.get("apply_links") or [])]
             if isinstance(url, str) and official(url)] if citations else []
    return {"scheme_key": scheme_key, "name": doc.get("name"), "state": doc.get("state"),
            "authority": citations[0]["authority"] if citations else None, "citations": citations,
            "source_url": citations[0]["url"] if citations else None, "apply_links": links,
            "application_status": EligibilityEngine().evaluate(rules, CitizenProfile()).application_status if citations else None,
            "deadline": (rules.application_end_date or rules.official_expiry_date) if citations else None,
            "data": {k: data.get(k) for k in ("kind", "title", "description", "categories", "benefits", "level",
                                               "application_process", "eligibility", "exclusions") if citations}}


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=300)


@app.post("/schemes/{scheme_key}/ask")
def ask(scheme_key: str, body: Question):
    doc = lookup(scheme_key)
    return answer(body.question, verified(doc, _get_scheme_rules_from_doc(doc)))


def relevant(profile, include_unmet=False):
    query = public_filter()
    if profile.state:
        query["$or"] = [{"state": re.compile("^" + re.escape(profile.state) + "$", re.I)},
                        {"state": re.compile(r"^(all\s*india|national|central)$", re.I)},
                        {"data.level": re.compile("^central", re.I)}]
    for doc in schemes_collection.find(query, {"history": 0}).sort("published_at", -1):
        rules = _get_scheme_rules_from_doc(doc)
        result = guidance(doc, rules, profile)
        if result["citations"] and (include_unmet or result["status"] != "ineligible"):
            yield doc, rules, result


@app.get("/documents/checklist")
def checklist(user: ClerkUser = Depends(require_owner)):
    saved = UserProfileService.get_profile(clerk_user_id=user.clerk_user_id) or {}
    profile = UserProfileService.to_engine_profile(saved)
    items = {}
    for doc, _, result in relevant(profile):
        for entry in result["checklist"]:
            row = items.setdefault(entry["name"], {**entry, "schemes": []})
            row["schemes"].append({"name": doc["name"], "scheme_key": doc["scheme_key"]})
    return {"documents": list(items.values()), "available": profile.documents, "self_reported": True}


def alerts(saved):
    if not saved.get("reminders_enabled"):
        return [], []
    profile = UserProfileService.to_engine_profile(saved)
    today = date.today()
    events, updates = [], []
    for key, day in (saved.get("reminder_dates") or {}).items():
        if day >= today.isoformat():
            events.append({"title": key, "subtitle": "Your reminder · " + day, "date": day})
    for doc, rules, result in relevant(profile, include_unmet=True):
        link = result["source_url"]
        title = doc.get("name") or doc["scheme_key"]
        published = doc.get("published_at")
        if published and result["status"] != "ineligible":
            read = saved.get("notifications_read_at")
            updates.append({"title": title, "message": "Reviewed catalogue update", "category": "new_scheme",
                            "action_url": link, "scheme_slug": doc["scheme_key"],
                            "timestamp": published.date().isoformat(), "is_read": bool(read and read >= published)})
        if profile.dob and profile.calculate_age() is not None:
            for c in criteria(rules.root_group):
                if c.condition_type.value != "age" or c.min_value is None or profile.calculate_age() >= c.min_value:
                    continue
                future = profile.model_copy(update={"age": int(c.min_value)})
                if EligibilityEngine().evaluate(rules, future).status == EvaluationStatus.INELIGIBLE:
                    continue
                if not c.min_value.is_integer():
                    continue
                dob = profile.birth_date()
                if not dob or dob.year + int(c.min_value) > 9999:
                    continue
                try:
                    milestone = dob.replace(year=dob.year + int(c.min_value))
                except ValueError:
                    # Leap day. Avoid guessing the applicable legal anniversary.
                    continue
                end = rules.application_end_date or rules.official_expiry_date
                if end and end < milestone.isoformat():
                    continue
                events.append({"title": title, "subtitle": milestone.isoformat() + " · " + c.description,
                               "milestone_date": milestone.isoformat(), "action_url": link,
                               "scheme_slug": doc["scheme_key"], "action_label": "Read rule"})
    return sorted(events, key=lambda row: row.get("date") or row["milestone_date"]), updates


@app.get("/upcoming-milestones")
def milestones(user: ClerkUser = Depends(require_owner)):
    return {"milestones": alerts(UserProfileService.get_profile(clerk_user_id=user.clerk_user_id) or {})[0]}


@app.get("/notifications")
def notifications(user: ClerkUser = Depends(require_owner)):
    saved = UserProfileService.get_profile(clerk_user_id=user.clerk_user_id) or {}
    events, updates = alerts(saved)
    read = saved.get("notifications_read_at")
    rows = [dict(e, message=e["subtitle"], category="document",
                 is_read=bool(read and read.date() == date.today())) for e in events] + updates[:50]
    return {"notifications": rows, "total": len(rows),
            "unread_count": sum(not e.get("is_read") for e in rows)}


@app.post("/documents/preview")
def preview(profile: CitizenProfile):
    """Unsaved form answers never enter a shared index or collection."""
    return {"documents": sorted({item["name"] for _, _, result in relevant(profile)
                                 for item in result["checklist"]})}
