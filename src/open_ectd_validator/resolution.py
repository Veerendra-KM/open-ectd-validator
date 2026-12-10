"""Local reviewer disposition storage, separate from immutable validation findings."""

import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

STATUSES = {"Open", "In Review", "Resolved", "Accepted"}
STORE_VERSION = "1.0"


def default_store_path(submission_root: str | Path) -> Path:
    """Return a sidecar location outside the selected submission package."""
    root = Path(submission_root).expanduser().resolve()
    key = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:20]
    return root.parent / ".open-ectd-validator" / f"{key}-review.json"


def load_resolutions(path: str | Path) -> dict:
    """Load reviewer decisions without changing or rewriting validation findings."""
    store_path = Path(path)
    if not store_path.exists():
        return {"store_version": STORE_VERSION, "resolutions": {}}
    data = json.loads(store_path.read_text(encoding="utf-8"))
    if data.get("store_version") != STORE_VERSION or not isinstance(data.get("resolutions"), dict):
        raise ValueError("Unsupported or malformed resolution sidecar.")
    for finding_id, item in data["resolutions"].items():
        if not isinstance(finding_id, str) or not isinstance(item, dict):
            raise ValueError("Invalid resolution entry.")
        if item.get("status") not in STATUSES:
            raise ValueError(f"Invalid reviewer status for finding {finding_id}.")
    return data


def update_resolution(
    store: dict,
    finding_id: str,
    *,
    status: str | None = None,
    reviewer: str | None = None,
    comment: str | None = None,
    resolution_note: str | None = None,
    updated_at: datetime | None = None,
) -> dict:
    """Return a new sidecar document with one finding's reviewer disposition."""
    if status is not None and status not in STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(sorted(STATUSES))}")
    if not finding_id or not isinstance(finding_id, str):
        raise ValueError("A non-empty finding ID is required.")
    result = json.loads(json.dumps(store))
    item = result.setdefault("resolutions", {}).get(finding_id, {
        "status": "Open",
        "reviewer": "",
        "comment": "",
        "resolution_note": "",
        "created_at": None,
        "updated_at": None,
        "resolved_at": None,
    })
    previous = {key: item.get(key) for key in ("status", "reviewer", "comment", "resolution_note")}
    timestamp = updated_at or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    stamp = timestamp.astimezone(timezone.utc).isoformat()
    item["status"] = status or item["status"]
    for key, value in (
        ("reviewer", reviewer),
        ("comment", comment),
        ("resolution_note", resolution_note),
    ):
        if value is not None:
            item[key] = value
    item["created_at"] = item["created_at"] or stamp
    item["updated_at"] = stamp
    if status in {"Resolved", "Accepted"}:
        item["resolved_at"] = stamp
    elif status in {"Open", "In Review"}:
        item["resolved_at"] = None
    result["resolutions"][finding_id] = item
    changed = {
        key: {"previous": previous.get(key), "new": item.get(key)}
        for key in previous if previous.get(key) != item.get(key)
    }
    if changed:
        result.setdefault("audit_events", []).append({
            "event_id": uuid.uuid4().hex,
            "finding_id": finding_id,
            "occurred_at": stamp,
            "actor": item.get("reviewer") or "Unspecified",
            "event_type": "review_decision_updated",
            "changes": changed,
        })
    result.setdefault("audit_events", [])
    result["store_version"] = STORE_VERSION
    return result


def save_resolutions(store: dict, path: str | Path) -> Path:
    """Atomically persist only reviewer metadata to a separate sidecar file."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(store, indent=2, ensure_ascii=False) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=destination.name, suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(payload)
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


def attach_resolutions(findings: Iterable[dict], store: dict) -> list[dict]:
    """Create report copies enriched with reviewer metadata; source findings stay untouched."""
    decisions = store.get("resolutions", {})
    enriched = []
    for finding in findings:
        item = dict(finding)
        item["review"] = dict(decisions.get(item.get("finding_id"), {
            "status": "Open",
            "reviewer": "",
            "comment": "",
            "resolution_note": "",
            "created_at": None,
            "updated_at": None,
            "resolved_at": None,
        }))
        enriched.append(item)
    return enriched


def compare_reports(before: dict, after: dict) -> dict:
    """Compare report snapshots by stable finding ID, preserving each snapshot."""
    before_items = {item["finding_id"]: item for item in before.get("findings", [])}
    after_items = {item["finding_id"]: item for item in after.get("findings", [])}
    before_ids, after_ids = set(before_items), set(after_items)
    resolved_ids = sorted(before_ids - after_ids)
    new_ids = sorted(after_ids - before_ids)
    persistent_ids = sorted(before_ids & after_ids)
    return {
        "before_generated_at": before.get("generated_at"),
        "after_generated_at": after.get("generated_at"),
        "before_total": len(before_ids),
        "after_total": len(after_ids),
        "resolved_or_not_reproduced": [
            {"finding_id": key, "rule_id": before_items[key].get("rule_id"),
             "path": before_items[key].get("path"), "message": before_items[key].get("message")}
            for key in resolved_ids
        ],
        "new_findings": [
            {"finding_id": key, "rule_id": after_items[key].get("rule_id"),
             "path": after_items[key].get("path"), "message": after_items[key].get("message")}
            for key in new_ids
        ],
        "persistent_findings": [
            {"finding_id": key, "rule_id": after_items[key].get("rule_id"),
             "path": after_items[key].get("path"), "message": after_items[key].get("message")}
            for key in persistent_ids
        ],
        "note": "A finding absent from the later run was not reproduced by that run; this comparison does not independently prove remediation or regulatory acceptance.",
    }
