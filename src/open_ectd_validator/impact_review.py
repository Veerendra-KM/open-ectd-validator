"""Local, auditable review workspace for candidate regulatory impact records."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STORE_VERSION = "1.0"
REVIEW_STATUSES = {
    "Pending", "In Review", "Confirmed", "Rejected",
    "Deferred", "Needs More Information",
}


def default_impact_review_path() -> Path:
    """Return the shared user-level review registry, outside submission folders."""
    return Path.home() / ".open-ectd-validator" / "impact-reviews" / "registry.json"


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_impact_reviews(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path or default_impact_review_path())
    if not target.exists():
        return {"store_version": STORE_VERSION, "reviews": [], "audit_events": []}
    data = json.loads(target.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("store_version") != STORE_VERSION
            or not isinstance(data.get("reviews"), list)
            or not isinstance(data.get("audit_events"), list)):
        raise ValueError("Unsupported or malformed impact review registry.")
    ids = set()
    for item in data["reviews"]:
        if not isinstance(item, dict) or not item.get("review_id"):
            raise ValueError("Invalid impact review record.")
        if item["review_id"] in ids:
            raise ValueError("Duplicate impact review ID.")
        ids.add(item["review_id"])
        if item.get("status") not in REVIEW_STATUSES:
            raise ValueError("Invalid impact review status.")
    return data


def save_impact_reviews(store: dict[str, Any], path: str | Path | None = None) -> Path:
    if store.get("store_version") != STORE_VERSION:
        raise ValueError("Unsupported impact review registry schema.")
    destination = Path(path or default_impact_review_path())
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=destination.name, suffix=".tmp", dir=destination.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(json.dumps(store, indent=2, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return destination


def import_impact_assessment(
    store: dict[str, Any],
    assessment: dict[str, Any],
    *,
    project_id: str,
    product: str = "",
    application: str = "",
    authority: str = "",
    owner: str = "",
) -> tuple[dict[str, Any], list[str]]:
    """Create one review item per candidate impact; repeated imports are idempotent."""
    project_id = str(project_id).strip()
    if not project_id:
        raise ValueError("Project ID is required.")
    result = json.loads(json.dumps(store))
    existing = list(result.get("reviews", []))
    candidates = assessment.get("candidate_impacts", []) or [{
        "module_id": "Unmapped", "candidate_sections": [],
        "mapping_basis": ["no_candidate_location_identified"],
    }]
    created = []
    for index, candidate in enumerate(candidates):
        candidate_key = (
            f"{candidate.get('module_id', 'Unmapped')}:"
            + ",".join(candidate.get("candidate_sections", []))
        )
        duplicate = any(
            item.get("project_id") == project_id
            and item.get("assessment_id") == assessment.get("assessment_id")
            and item.get("candidate_key") == candidate_key
            and (not product or item.get("product") == str(product).strip())
            and (not application or item.get("application") == str(application).strip())
            and (not authority or item.get("authority") == str(authority).strip())
            for item in existing
        )
        if duplicate:
            continue
        review_id = uuid.uuid4().hex
        item = {
            "review_id": review_id,
            "project_id": project_id,
            "product": str(product).strip() or "Unspecified",
            "application": str(application).strip() or "Unspecified",
            "authority": str(authority).strip() or "Unspecified",
            "assessment_id": assessment.get("assessment_id"),
            "comparison_id": assessment.get("comparison_id"),
            "lifecycle_link": assessment.get("lifecycle_link", {}),
            "candidate_key": candidate_key,
            "candidate_impact": candidate,
            "correlated_findings": assessment.get("correlated_findings", []),
            "change_evidence": assessment.get("change_evidence", []),
            "status": "Pending",
            "owner": str(owner).strip(),
            "reviewer": "",
            "rationale": "",
            "evidence": [],
            "created_at": _stamp(),
            "updated_at": _stamp(),
        }
        result.setdefault("reviews", []).append(item)
        result.setdefault("audit_events", []).append({
            "event_id": uuid.uuid4().hex, "review_id": review_id,
            "occurred_at": item["created_at"], "actor": "System",
            "event_type": "candidate_impact_imported",
            "changes": {"status": {"previous": None, "new": "Pending"}},
            "source_assessment_id": assessment.get("assessment_id"),
        })
        created.append(review_id)
        existing.append(item)
    return result, created


def update_impact_review(
    store: dict[str, Any],
    review_id: str,
    *,
    status: str | None = None,
    owner: str | None = None,
    reviewer: str | None = None,
    rationale: str | None = None,
) -> dict[str, Any]:
    if status is not None and status not in REVIEW_STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(sorted(REVIEW_STATUSES))}")
    result = json.loads(json.dumps(store))
    item = next((entry for entry in result.get("reviews", [])
                 if entry.get("review_id") == review_id), None)
    if item is None:
        raise KeyError(f"Unknown impact review: {review_id}")
    previous = {key: item.get(key) for key in ("status", "owner", "reviewer", "rationale")}
    proposed = {
        "status": status if status is not None else item["status"],
        "owner": owner if owner is not None else item.get("owner", ""),
        "reviewer": reviewer if reviewer is not None else item.get("reviewer", ""),
        "rationale": rationale if rationale is not None else item.get("rationale", ""),
    }
    if proposed["status"] in {"Confirmed", "Rejected"}:
        if not str(proposed["reviewer"]).strip():
            raise ValueError("A reviewer is required to confirm or reject an impact.")
        if not str(proposed["rationale"]).strip():
            raise ValueError("A documented rationale is required to confirm or reject an impact.")
    changed = {key: {"previous": previous.get(key), "new": value}
               for key, value in proposed.items() if previous.get(key) != value}
    if not changed:
        return result
    item.update(proposed)
    item["updated_at"] = _stamp()
    result.setdefault("audit_events", []).append({
        "event_id": uuid.uuid4().hex, "review_id": review_id,
        "occurred_at": item["updated_at"],
        "actor": item.get("reviewer") or item.get("owner") or "Unspecified",
        "event_type": "impact_review_updated", "changes": changed,
    })
    return result


def add_impact_evidence(
    store: dict[str, Any],
    review_id: str,
    *,
    title: str,
    note: str = "",
    file_path: str | Path | None = None,
    added_by: str = "",
) -> dict[str, Any]:
    title = str(title).strip()
    if not title:
        raise ValueError("Evidence title is required.")
    result = json.loads(json.dumps(store))
    item = next((entry for entry in result.get("reviews", [])
                 if entry.get("review_id") == review_id), None)
    if item is None:
        raise KeyError(f"Unknown impact review: {review_id}")
    evidence = {
        "evidence_id": uuid.uuid4().hex,
        "title": title,
        "note": str(note).strip(),
        "added_by": str(added_by).strip(),
        "added_at": _stamp(),
        "file_path": None,
        "sha256": None,
        "file_size": None,
    }
    if file_path is not None:
        path = Path(file_path).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("Evidence attachment must be a file.")
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        evidence.update({
            "file_path": str(path), "sha256": digest.hexdigest(), "file_size": size,
        })
    item.setdefault("evidence", []).append(evidence)
    item["updated_at"] = evidence["added_at"]
    result.setdefault("audit_events", []).append({
        "event_id": uuid.uuid4().hex, "review_id": review_id,
        "occurred_at": evidence["added_at"],
        "actor": evidence["added_by"] or "Unspecified",
        "event_type": "impact_evidence_added",
        "changes": {"evidence": {"previous": None, "new": {
            "evidence_id": evidence["evidence_id"], "title": title,
            "file_path": evidence["file_path"], "sha256": evidence["sha256"],
        }}},
    })
    return result


def summarize_impact_reviews(store: dict[str, Any]) -> dict[str, Any]:
    """Summarize decisions across distinct project/product/application/authority scopes."""
    reviews = store.get("reviews", [])
    by_status = {status: sum(item.get("status") == status for item in reviews)
                 for status in sorted(REVIEW_STATUSES)}
    by_application: dict[tuple, dict[str, Any]] = {}
    for item in reviews:
        key = (
            item.get("project_id", "Unassigned"),
            item.get("product", "Unspecified"),
            item.get("application", "Unspecified"),
            item.get("authority", "Unspecified"),
        )
        group = by_application.setdefault(key, {
            "project_id": key[0], "product": key[1],
            "application": key[2], "authority": key[3],
            "total": 0, "by_status": {status: 0 for status in sorted(REVIEW_STATUSES)},
        })
        group["total"] += 1
        group["by_status"][item["status"]] += 1
    return {
        "total": len(reviews),
        "by_status": by_status,
        "applications": sorted(
            by_application.values(),
            key=lambda item: (item["project_id"], item["application"], item["authority"]),
        ),
    }

def get_impact_review_audit(store: dict[str, Any], review_id: str) -> list[dict[str, Any]]:
    return [event for event in store.get("audit_events", [])
            if event.get("review_id") == review_id]
