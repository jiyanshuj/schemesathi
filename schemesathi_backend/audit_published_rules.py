"""Read-only audit of published scheme rules against the current verifier.

Never writes to the database: it only runs ``find`` and prints a JSON report. Records are grouped by
provenance (machine validated vs human reviewed) so a stricter verifier can be applied to old records
without altering or unpublishing anything. Exit status 1 means at least one record fails the audit.

    python audit_published_rules.py                  # stored citations only (no network)
    python audit_published_rules.py --live           # also re-fetch the official pages (HTTP GET only)
    python audit_published_rules.py --level machine  # only machine-validated records
"""
import argparse
import json
import os
import sys

import auto_publisher
import evidence
import eligibility_engine as ee


def provenance(doc, rules):
    level = doc.get("verification_level")
    if not level:
        machine = doc.get("approval_source") == "machine-verifier-v1" or getattr(rules, "approved_by", None) == "machine-verifier-v1"
        level = "machine_validated" if machine else "human_reviewed"
    return level


def audit_record(doc, live=False, fetch=None):
    """Return the audit result for one published record. Pure: no database access."""
    key = doc.get("scheme_key")
    out = {"scheme_key": key, "name": doc.get("name"), "state": doc.get("state")}
    try:
        rules = ee.StructuredSchemeRules.model_validate(doc.get("structured_rules") or {})
        passages = [evidence.Passage.model_validate(c) for c in doc.get("citations", [])]
    except Exception as exc:  # noqa: BLE001
        return {**out, "provenance": "unknown", "passed": False, "errors": [f"unreadable record: {type(exc).__name__}"]}
    out["provenance"] = provenance(doc, rules)
    out["verifier_version"] = doc.get("verifier_version")
    source = "\n".join(dict.fromkeys(p.quote for p in passages))
    errors = []
    if live:
        try:
            fetch = fetch or evidence.text_of
            pages = {}
            for p in passages:
                if p.url not in pages:
                    pages[p.url] = "\n".join(str(v) for v in fetch(p.url).values())
            source = "\n".join(pages.values()) or source
        except Exception as exc:  # noqa: BLE001
            errors.append(f"live source unavailable: {type(exc).__name__}")
    ok, problems = evidence.verify_scheme_rules_semantically(rules, passages, source_text=source)
    errors.extend(problems)
    if out["provenance"] == "machine_validated" and (doc.get("verifier_version") or 1) < auto_publisher.VERIFIER_VERSION:
        out["note"] = "published under an older, weaker verifier"
    return {**out, "passed": ok and not any(e.startswith("live source") for e in errors), "errors": errors}


def audit(collection, level="all", live=False, limit=0, fetch=None):
    query = {"published": True, "structured_rules": {"$exists": True}}
    cursor = collection.find(query, {"history": 0})
    if limit:
        cursor = cursor.limit(limit)
    results = []
    for doc in cursor:
        result = audit_record(doc, live=live, fetch=fetch)
        if level == "all" or result["provenance"].startswith(level):
            results.append(result)
    failed = [r for r in results if not r["passed"]]
    return {"audited": len(results), "passed": len(results) - len(failed), "failed": len(failed),
            "by_provenance": {p: sum(1 for r in results if r["provenance"] == p) for p in sorted({r["provenance"] for r in results})},
            "failures": failed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--level", choices=("all", "machine", "human"), default="all")
    parser.add_argument("--live", action="store_true", help="re-fetch official pages (read-only HTTP GET)")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    from database import db
    report = audit(db[os.getenv("SCHEMES_COLLECTION", "schemes")], args.level, args.live, args.limit)
    print(json.dumps(report, indent=2, default=str, ensure_ascii=False))
    sys.exit(1 if report["failed"] else 0)
