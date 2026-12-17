"""Operator CLI to verify official directory listings, without approving eligibility."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from pymongo import UpdateOne

from listing_verifier import PENDING, verify
from official_sources import candidate_links, fetch_all
from state_directories import DIRECTORIES, linked_directories


def snapshots(collection):
    fields = ("scheme_key", "name", "state", "source_url", "data", "content_hash", "revision",
              "is_active", "approval_status", "published", "official_expiry_date", "listing",
              "evidence_conflict", "evidence_unavailable")
    return list(collection.find(
        {"approval_status": {"$in": PENDING}, "published": {"$ne": True}},
        {field: 1 for field in fields},
    ).sort("scheme_key", 1))


def collect(docs, directory, cached_only):
    urls = set(DIRECTORIES)
    for doc in docs:
        urls.update(candidate_links(doc))
    pages = fetch_all(urls, directory, cached_only=cached_only)
    pages.update(fetch_all(linked_directories(pages), directory, cached_only=cached_only))
    return pages


def publish(collection, docs, matches, pages):
    """Compare-and-set each result, never upsert or change an approval decision."""
    operations = []
    for doc in docs:
        match = matches.get(doc["scheme_key"])
        old = doc.get("listing")
        if match:
            proof = dict(match, published=True, revision=doc.get("revision") or 0,
                         content_hash=doc["content_hash"], name=doc["name"], state=doc["state"])
            update = {"$set": {"listing": proof}}
        elif old and old["url"] in pages:
            # A rechecked page that failed or lost the title must not keep a listing live.
            update = {"$unset": {"listing": ""}}
        else:
            continue
        guard = {field: doc.get(field) for field in (
            "_id", "scheme_key", "content_hash", "name", "state", "approval_status", "revision",
            "is_active", "official_expiry_date", "evidence_conflict", "evidence_unavailable", "listing")}
        guard["published"] = {"$ne": True}
        operations.append(UpdateOne(guard, update))
    if not operations:
        return 0, 0
    result = collection.bulk_write(operations, ordered=False)
    return result.modified_count, len(operations) - result.matched_count


def run(collection, directory, cached_only=False, apply=False):
    docs = snapshots(collection)
    print(f"Checking {len(docs)} pending records", flush=True)
    pages = collect(docs, directory / "evidence", cached_only)
    matches, reasons = verify(docs, pages)
    summary = dict(total=len(docs), matched=len(matches), pending=dict(Counter(reasons.values())),
                   urls=len(pages), source_results=dict(Counter(p.get("error", "read") for p in pages.values())),
                   mode="publish" if apply else "preview")
    if apply:
        changed, conflicts = publish(collection, docs, matches, pages)
        summary.update(modified=changed, concurrent_changes=conflicts)
        from main import catalogue_filter
        current = {d["scheme_key"]: d["listing"] for d in collection.find(
            {"$and": [catalogue_filter(), {"published": {"$ne": True}}]},
            {"scheme_key": 1, "listing": 1})}
        summary.update(visible_listings=len(current), visible_total=collection.count_documents(catalogue_filter()))
    rows = []
    for doc in docs:
        key = doc["scheme_key"]
        row = dict(scheme_key=key, name=doc["name"], state=doc["state"],
                   result=reasons.get(key, "official_listing"), evidence=matches.get(key))
        if apply:
            row["visible_listing"] = key in current
        rows.append(row)
    timestamp = datetime.now(timezone.utc)
    path = directory / f"{summary['mode']}-{timestamp:%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps(dict(checked_at=timestamp, summary=summary, records=rows),
                               default=str, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(summary, indent=2))
    print(f"Report saved to {path}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path.home() / ".schemesathi" / "verification",
                        help="Private operator-owned location for source snapshots and reports")
    parser.add_argument("--cached-only", action="store_true", help="Use only snapshots less than 24 hours old")
    parser.add_argument("--publish", action="store_true", help="Apply verified directory changes to MongoDB")
    args = parser.parse_args()
    from database import db
    run(db[os.getenv("SCHEMES_COLLECTION", "schemes")], args.directory, args.cached_only, args.publish)
