"""Background personalized eligibility snapshots and deduplicated notification dispatch."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence
from urllib.request import Request, urlopen

from pymongo import ASCENDING, UpdateOne

import eligibility_engine as ee
import evidence
from user_profile_service import UserProfileService

logger = logging.getLogger("schemesathi.matcher")


class NotificationDispatcher:
    """Delivers persistent notifications to optional webhook endpoints without external paid APIs."""

    def __init__(self, webhook_url: Optional[str] = None, post_fn: Optional[Callable[[str, dict], Any]] = None) -> None:
        self.webhook_url = (webhook_url or os.getenv("NOTIFY_WEBHOOK_URL", "")).strip()
        self.post_fn = post_fn

    def dispatch(self, items: Sequence[Dict[str, Any]]) -> int:
        if not self.webhook_url or not items:
            return 0
        sent = 0
        for row in items:
            try:
                payload = {
                    "clerk_user_id": row["clerk_user_id"],
                    "category": row["category"],
                    "scheme_key": row.get("scheme_slug"),
                    "title": row["title"],
                    "message": row["message"],
                    "action_url": row.get("action_url"),
                    "timestamp": row.get("timestamp"),
                }
                if self.post_fn is not None:
                    self.post_fn(self.webhook_url, payload)
                else:
                    req = Request(
                        self.webhook_url,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json", "User-Agent": "SchemeSathi-Notifier/1.0"},
                        method="POST",
                    )
                    with urlopen(req, timeout=4):
                        pass
                sent += 1
            except Exception as exc:
                logger.warning("Notification webhook dispatch skipped: %s", type(exc).__name__)
        return sent


def _relevance_sort_key(item: Dict[str, Any], user_occ: str) -> tuple:
    title = (item.get("scheme_title") or "").lower()
    cat = str(item.get("category") or "").lower()
    desc = (item.get("description") or "").lower()
    occ_boost = 0
    if "student" in user_occ:
        if any(k in title or k in cat or k in desc for k in ("scholarship", "education", "student", "shiksha", "chhatravritti")):
            occ_boost = 2
        elif any(k in title or k in cat for k in ("agriculture", "gau", "krshak", "farmer")):
            occ_boost = -1
    elif "farmer" in user_occ:
        if any(k in title or k in cat or k in desc for k in ("kisan", "farmer", "agriculture", "krishi", "krshak")):
            occ_boost = 2
    return (item.get("match_percentage", 0), occ_boost)


class BackgroundEligibilityMatcher:
    """Computes user eligibility snapshots and emits idempotent deduplicated notifications."""

    def __init__(
        self,
        *,
        schemes_col: Any,
        profiles_col: Any,
        snapshots_col: Any,
        notifications_col: Any,
        dispatcher: Optional[NotificationDispatcher] = None,
        deadline_alert_days: int = 14,
    ) -> None:
        self.schemes_col = schemes_col
        self.profiles_col = profiles_col
        self.snapshots_col = snapshots_col
        self.notifications_col = notifications_col
        self.dispatcher = dispatcher or NotificationDispatcher()
        self.deadline_alert_days = deadline_alert_days
        self._ensure_indexes()

    def _ensure_indexes(self) -> None:
        try:
            self.snapshots_col.create_index([("clerk_user_id", ASCENDING)], unique=True, name="uniq_snapshot_user")
            self.notifications_col.create_index(
                [("clerk_user_id", ASCENDING), ("dedup_key", ASCENDING)],
                unique=True,
                name="uniq_user_notification_dedup",
            )
        except Exception:
            pass

    @staticmethod
    def _public_filter(today_iso: str) -> Dict[str, Any]:
        return {
            "published": True,
            "approval_status": "approved",
            "is_active": {"$ne": False},
            "$and": [{"$or": [{"official_expiry_date": None}, {"official_expiry_date": {"$gte": today_iso}}]}],
        }

    def _load_rules(self, doc: Dict[str, Any]) -> ee.StructuredSchemeRules:
        if isinstance(doc.get("structured_rules"), dict):
            try:
                return ee.StructuredSchemeRules.model_validate(doc["structured_rules"])
            except Exception:
                pass
        data = doc.get("data") or {}
        return ee.StructuredRuleExtractor.extract_from_scheme(
            scheme_key=doc.get("scheme_key") or "unknown",
            name=doc.get("name") or data.get("title") or "Scheme",
            state=doc.get("state") or data.get("state"),
            raw_eligibility=data.get("eligibility") or doc.get("original_eligibility_text") or "",
            raw_documents=data.get("documents_required") or doc.get("original_documents_text") or "",
            source_url=doc.get("source_url"),
            auto_approve=False,
        )

    def evaluate_profile_snapshot(self, saved_profile: Dict[str, Any], limit: int = 50) -> Dict[str, Any]:
        """Compute full personalized snapshot & persist idempotent notifications for one user."""
        uid = saved_profile["clerk_user_id"]
        profile = UserProfileService.to_engine_profile(saved_profile)
        today = ee._today_ist()
        today_iso = today.isoformat()
        now = datetime.now(timezone.utc)

        prior = self.snapshots_col.find_one({"clerk_user_id": uid}) or {}
        prior_eligible = set(prior.get("eligible_keys") or [])

        query: Dict[str, Any] = self._public_filter(today_iso)
        if profile.state and profile.state.strip().lower() != "all states":
            escaped = re.escape(profile.state.strip())
            query["$or"] = [
                {"state": re.compile(f"^{escaped}$", re.IGNORECASE)},
                {"state": re.compile(r"^(all\s*india|national|central)$", re.IGNORECASE)},
                {"data.level": re.compile(r"central", re.IGNORECASE)},
            ]

        eligible_list: List[Dict[str, Any]] = []
        needs_more_info_list: List[Dict[str, Any]] = []
        application_closed_list: List[Dict[str, Any]] = []
        ineligible_list: List[Dict[str, Any]] = []
        pending_alerts: List[Dict[str, Any]] = []

        reminders_on = bool(saved_profile.get("reminders_enabled"))
        cutoff_deadline = (today + timedelta(days=self.deadline_alert_days)).isoformat()

        for doc in self.schemes_col.find(query, {"history": 0}):
            rules = self._load_rules(doc)
            res_dict = evidence.guidance(doc, rules, profile)
            if not res_dict.get("citations"):
                continue

            data = doc.get("data") or {}
            title = data.get("title") or doc.get("name") or rules.scheme_key
            res_dict["scheme_title"] = res_dict["name"] = res_dict["title"] = title
            res_dict["category"] = data.get("categories") or data.get("category") or "General"
            res_dict["benefits"] = data.get("benefits") or ""
            res_dict["description"] = data.get("description") or ""
            res_dict["level"] = data.get("level") or ""
            res_dict["state"] = doc.get("state") or data.get("state")
            res_dict["tags"] = data.get("tags") or []
            res_dict["official_link"] = res_dict.get("source_url")

            if res_dict["status"] == ee.EvaluationStatus.ELIGIBLE:
                if not res_dict["is_application_open"]:
                    application_closed_list.append(res_dict)
                else:
                    eligible_list.append(res_dict)
                    if reminders_on and rules.scheme_key not in prior_eligible:
                        pending_alerts.append({
                            "clerk_user_id": uid,
                            "dedup_key": f"eligible:{rules.scheme_key}:v{rules.rule_version}",
                            "title": title,
                            "message": "Newly matched: Your profile satisfies all reviewed eligibility conditions.",
                            "category": "newly_eligible",
                            "priority": "high",
                            "action_url": res_dict.get("source_url"),
                            "scheme_slug": rules.scheme_key,
                            "timestamp": today_iso,
                            "created_at": now,
                            "is_read": False,
                        })
            elif res_dict["status"] == ee.EvaluationStatus.NEEDS_MORE_INFORMATION:
                needs_more_info_list.append(res_dict)
            else:
                ineligible_list.append(res_dict)

            if reminders_on and res_dict["status"] != ee.EvaluationStatus.INELIGIBLE:
                rev = int(doc.get("revision") or rules.rule_version or 1)
                if doc.get("policy_changed_at") and doc.get("rule_diff_summary"):
                    pending_alerts.append({
                        "clerk_user_id": uid,
                        "dedup_key": f"policy:{rules.scheme_key}:rev{rev}",
                        "title": title,
                        "message": f"Policy update: {doc['rule_diff_summary']}",
                        "category": "policy_change",
                        "priority": "medium",
                        "action_url": res_dict.get("source_url"),
                        "scheme_slug": rules.scheme_key,
                        "timestamp": today_iso,
                        "created_at": now,
                        "is_read": False,
                    })

                deadline = rules.application_end_date or rules.official_expiry_date
                if deadline and today_iso <= deadline <= cutoff_deadline:
                    pending_alerts.append({
                        "clerk_user_id": uid,
                        "dedup_key": f"deadline:{rules.scheme_key}:{deadline}",
                        "title": title,
                        "message": f"Deadline approaching on {deadline}",
                        "category": "urgent",
                        "priority": "urgent",
                        "action_url": res_dict.get("source_url"),
                        "scheme_slug": rules.scheme_key,
                        "timestamp": today_iso,
                        "created_at": now,
                        "is_read": False,
                    })

                missing_docs = res_dict.get("mandatory_documents_missing") or res_dict.get("missing_documents") or []
                if missing_docs:
                    digest = hashlib.sha1("|".join(sorted(missing_docs)).encode("utf-8")).hexdigest()[:10]
                    preview = ", ".join(missing_docs[:2])
                    if len(missing_docs) > 2:
                        preview += f" (+{len(missing_docs) - 2} more)"
                    pending_alerts.append({
                        "clerk_user_id": uid,
                        "dedup_key": f"doc:{rules.scheme_key}:{digest}",
                        "title": title,
                        "message": f"Missing documents: {preview}",
                        "category": "document_missing",
                        "priority": "high",
                        "action_url": res_dict.get("source_url"),
                        "scheme_slug": rules.scheme_key,
                        "timestamp": today_iso,
                        "created_at": now,
                        "is_read": False,
                    })

        user_occ = (profile.occupation or "").lower()
        eligible_list.sort(key=lambda it: _relevance_sort_key(it, user_occ), reverse=True)
        needs_more_info_list.sort(key=lambda it: _relevance_sort_key(it, user_occ), reverse=True)

        total = sum(map(len, (eligible_list, needs_more_info_list, application_closed_list, ineligible_list)))
        snapshot = {
            "clerk_user_id": uid,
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
            "eligible_keys": sorted(x["scheme_key"] for x in eligible_list),
            "eligible": eligible_list[:limit],
            "needs_more_information": needs_more_info_list[:limit],
            "application_closed": application_closed_list[:limit],
            "ineligible": ineligible_list[:limit],
            "profile_updated_at": saved_profile.get("updated_at"),
            "computed_at": now,
        }

        self.snapshots_col.update_one(
            {"clerk_user_id": uid},
            {"$set": snapshot},
            upsert=True,
        )

        newly_created: List[Dict[str, Any]] = []
        if pending_alerts:
            ops = [
                UpdateOne(
                    {"clerk_user_id": item["clerk_user_id"], "dedup_key": item["dedup_key"]},
                    {"$setOnInsert": item},
                    upsert=True,
                )
                for item in pending_alerts
            ]
            res = self.notifications_col.bulk_write(ops, ordered=False)
            if res.upserted_count:
                upserted_ids = set(res.upserted_ids.values())
                newly_created = list(self.notifications_col.find({"_id": {"$in": list(upserted_ids)}}, {"_id": 0}))
                self.dispatcher.dispatch(newly_created)

        return {
            "snapshot": snapshot,
            "notifications_created": len(newly_created),
        }

    def recalculate_affected_users(
        self,
        *,
        changed_states: Optional[Iterable[str]] = None,
        batch_limit: int = 500,
    ) -> Dict[str, int]:
        """Recalculate citizens in changed states (or all active users if Central changed / birthday sweep)."""
        states = {s.strip() for s in (changed_states or []) if s and s.strip()}
        query: Dict[str, Any] = {"clerk_user_id": {"$type": "string"}}
        if states and not any(s.casefold() in ("central", "all india", "national") for s in states):
            query["$or"] = [
                {"state": {"$in": list(states)}},
                {"state": None},
                {"state": {"$exists": False}},
            ]
        users = list(self.profiles_col.find(query).limit(batch_limit))
        users_updated = 0
        alerts_created = 0
        for prof in users:
            out = self.evaluate_profile_snapshot(prof)
            users_updated += 1
            alerts_created += out["notifications_created"]
        return {"users_recalculated": users_updated, "notifications_created": alerts_created}
