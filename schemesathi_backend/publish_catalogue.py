"""Review a batch from terminal using an authorized database operator's credentials.

The first pass verifies the official pages without publishing anything. Commit
only the exact inspected batch with --publish and the resulting digest. No HTTP
route accepts this operation or supplies an operator identity.
"""
import argparse
import hashlib
import json
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from pymongo.errors import PyMongoError

from evidence import official
from main import AdminReviewRequest, CatalogueCandidate, prepare_review, save_review, schemes_collection
from scheme_updater_worker import build_scheme_doc


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheme_key: str = Field(min_length=1)
    expected_hash: str = Field(min_length=1)
    expected_revision: int = Field(ge=0)
    listing: CatalogueCandidate
    decision: AdminReviewRequest


def prepare(entry, operator):
    """Only refresh the identified pending record. Never auto-approve scraper output."""
    item, review = entry.listing, entry.decision
    if review.action != "approve" or not review.structured_rules or not review.evidence:
        raise ValueError("Explicit structured rules, evidence and approval are required")
    if item.url != review.evidence[0].url or (item.apply_link and not official(item.apply_link)):
        raise ValueError("Check the official source and application link")
    if any(not s or len(s) > 100 for s in item.categories):
        raise ValueError("Invalid category")
    old = schemes_collection.find_one({"scheme_key": entry.scheme_key}, {"history": 0})
    if (not old or old.get("published") or old.get("is_active") is False
            or old.get("approval_status") not in {"pending_review", "needs_admin_review"}
            or old.get("revision", 0) != entry.expected_revision
            or old.get("content_hash") != entry.expected_hash or item.state != old.get("state")):
        raise ValueError("Record absent, changed or no longer pending")
    data = item.model_dump(exclude_none=True)
    if old.get("data", {}).get("slug"):
        data["slug"] = old["data"]["slug"]
    if old["name"] != item.title:
        data["tags"] = [old["name"]]
    formatted = build_scheme_doc(item.state, data)
    if not formatted:
        raise ValueError("Invalid listing")
    updates = dict(name=item.title, data=formatted.data, content_hash=formatted.content_hash,
                   import_hash=old.get("import_hash") or entry.expected_hash,
                   original_eligibility_text=item.eligibility, original_documents_text=item.documents_required)
    review.structured_rules.update(content_hash=formatted.content_hash, original_eligibility_text=item.eligibility,
                                   original_documents_text=item.documents_required)
    fields, event = prepare_review({**old, **updates}, review, "catalogue-cli:" + operator)
    fields.update(updates)
    event["previous"] = {k: old[k] for k in (*updates, "source_url", "structured_rules",
                                              "approval_status") if k in old}
    event["listing"] = formatted.data
    return old, fields, event


def run(path, operator, publish=None):
    content = path.read_bytes()
    entries = TypeAdapter(list[Entry]).validate_json(content)
    if not entries or len({x.scheme_key for x in entries}) != len(entries):
        raise ValueError("Supply a nonempty batch with distinct scheme keys")
    digest = hashlib.sha256(content)
    digest.update(operator.encode())
    prepared = []
    for entry in entries:
        print(entry.scheme_key, entry.listing.title, flush=True)
        old, fields, event = prepare(entry, operator)
        prepared.append((old, fields, event))
        for citation in fields["citations"]:
            digest.update(citation["page_hash"].encode())
            print(" ", citation["url"], citation["section"], citation["page"] or "")
    stamp = digest.hexdigest()
    if not publish:
        print("Verified without publishing. Review the file and sources before using --publish", stamp)
        return stamp
    if publish != stamp:
        raise ValueError("Batch, operator or source text changed. Inspect the new snapshot first.")
    for old, fields, event in prepared:
        event["batch_digest"] = stamp
        print(json.dumps(save_review(old, fields, event)), flush=True)
    return stamp


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("--operator", help="Audit label of the operator performing this review")
    parser.add_argument("--publish", metavar="DIGEST", help="Commit this inspected batch")
    parser.add_argument("--schema", action="store_true")
    args = parser.parse_args()
    if args.schema:
        print(json.dumps(TypeAdapter(list[Entry]).json_schema(), indent=2))
    elif not args.file or not (args.operator or "").strip():
        parser.error("Provide a review file and --operator")
    else:
        try:
            run(args.file, args.operator.strip(), args.publish)
        except HTTPException as exc:
            parser.error(exc.detail)
        except PyMongoError:
            parser.error("Database operation failed. Check connection and permissions.")
        except ValueError as exc:
            parser.error(str(exc))
