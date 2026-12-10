"""Structured corrective-action plans stored separately from validator findings."""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from typing import Any

PLAN_STATUSES = {"Draft", "Planned", "In Progress", "Implemented", "Verified", "Rejected"}
CHECK_STATUSES = {"Pending", "Pass", "Fail"}

def _stamp(value: datetime | None = None) -> str:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).isoformat()

def _event(store: dict, finding_id: str, event_type: str, actor: str, changes: dict, timestamp: str) -> None:
    store.setdefault("audit_events", []).append({
        "event_id": uuid.uuid4().hex, "finding_id": finding_id,
        "occurred_at": timestamp, "actor": actor or "Unspecified",
        "event_type": event_type, "changes": changes,
    })

def create_remediation_plan(store: dict[str, Any], finding: dict[str, Any], *,
    owner: str = "", action: str = "", rationale: str = "",
    evidence_required: list[str] | None = None,
    verification_steps: list[str] | None = None,
    created_at: datetime | None = None) -> dict[str, Any]:
    """Create a draft plan without mutating the source finding."""
    finding_id = finding.get("finding_id")
    if not isinstance(finding_id, str) or not finding_id:
        raise ValueError("A stable finding_id is required.")
    result = json.loads(json.dumps(store))
    plans = result.setdefault("remediation_plans", {})
    if finding_id in plans:
        return result
    context = finding.get("regulatory_context") or {}
    relationship = finding.get("rule_relationship") or {}
    timestamp = _stamp(created_at)
    plan = {
        "plan_id": uuid.uuid4().hex, "finding_id": finding_id,
        "rule_id": finding.get("rule_id", ""), "status": "Draft",
        "owner": owner, "action": action or relationship.get("remediation") or finding.get("recommendation", ""),
        "rationale": rationale, "authority": context.get("authority"),
        "criterion_id": context.get("criterion_id"), "source_url": context.get("source_url"),
        "evidence_required": list(evidence_required or []), "evidence": [],
        "verification_steps": [
            {"step_id": uuid.uuid4().hex, "description": step, "status": "Pending",
             "result_note": "", "verified_by": "", "verified_at": None}
            for step in (verification_steps or [])
        ],
        "approval": {"approved": False, "reviewer": "", "approved_at": None, "note": ""},
        "created_at": timestamp, "updated_at": timestamp,
    }
    plans[finding_id] = plan
    _event(result, finding_id, "remediation_plan_created", owner,
           {"status": {"previous": None, "new": "Draft"},
            "action": {"previous": None, "new": plan["action"]}}, timestamp)
    return result

def update_remediation_plan(store: dict[str, Any], finding_id: str, *,
    status: str | None = None, owner: str | None = None,
    action: str | None = None, rationale: str | None = None,
    updated_at: datetime | None = None) -> dict[str, Any]:
    if status is not None and status not in PLAN_STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(sorted(PLAN_STATUSES))}")
    if status == "Verified":
        raise ValueError("Verified status is assigned only after all verification steps pass.")
    result = json.loads(json.dumps(store))
    plan = result.get("remediation_plans", {}).get(finding_id)
    if not plan:
        raise ValueError("No remediation plan exists for this finding.")
    if plan.get("approval", {}).get("approved") and status not in (None, "Verified"):
        raise ValueError("Approved plan is locked.")
    before = {key: plan.get(key) for key in ("status", "owner", "action", "rationale")}
    for key, value in (("status", status), ("owner", owner), ("action", action), ("rationale", rationale)):
        if value is not None:
            plan[key] = value
    timestamp = _stamp(updated_at)
    plan["updated_at"] = timestamp
    changes = {key: {"previous": before[key], "new": plan.get(key)}
               for key in before if before[key] != plan.get(key)}
    if changes:
        _event(result, finding_id, "remediation_plan_updated", owner or plan.get("owner", ""),
               changes, timestamp)
    return result

def add_remediation_evidence(store: dict[str, Any], finding_id: str, *,
    description: str, evidence_type: str, reference: str = "",
    added_by: str = "", added_at: datetime | None = None) -> dict[str, Any]:
    if not description.strip() or not evidence_type.strip():
        raise ValueError("Evidence description and type are required.")
    result = json.loads(json.dumps(store))
    plan = result.get("remediation_plans", {}).get(finding_id)
    if not plan:
        raise ValueError("No remediation plan exists for this finding.")
    evidence = {"evidence_id": uuid.uuid4().hex, "description": description.strip(),
                "evidence_type": evidence_type.strip(), "reference": reference.strip(),
                "added_by": added_by.strip(), "added_at": _stamp(added_at)}
    plan.setdefault("evidence", []).append(evidence)
    plan["updated_at"] = evidence["added_at"]
    _event(result, finding_id, "remediation_evidence_added", added_by,
           {"evidence": {"previous": None, "new": evidence}}, evidence["added_at"])
    return result

def record_verification(store: dict[str, Any], finding_id: str, step_id: str, *,
    status: str, result_note: str, verified_by: str,
    verified_at: datetime | None = None) -> dict[str, Any]:
    if status not in CHECK_STATUSES:
        raise ValueError(f"Verification status must be one of: {', '.join(sorted(CHECK_STATUSES))}")
    if not verified_by.strip() or not result_note.strip():
        raise ValueError("Verifier and result note are required.")
    result = json.loads(json.dumps(store))
    plan = result.get("remediation_plans", {}).get(finding_id)
    if not plan:
        raise ValueError("No remediation plan exists for this finding.")
    if plan.get("approval", {}).get("approved"):
        raise ValueError("Approved plan is locked.")
    step = next((item for item in plan.get("verification_steps", [])
                 if item.get("step_id") == step_id), None)
    if not step:
        raise ValueError("Verification step was not found.")
    before = {key: step.get(key) for key in ("status", "result_note", "verified_by")}
    timestamp = _stamp(verified_at)
    step.update({"status": status, "result_note": result_note,
                 "verified_by": verified_by, "verified_at": timestamp})
    plan["updated_at"] = timestamp
    changes = {key: {"previous": before[key], "new": step.get(key)}
               for key in before if before[key] != step.get(key)}
    _event(result, finding_id, "remediation_verification_recorded", verified_by,
           {"step_id": {"previous": None, "new": step_id}, **changes}, timestamp)
    if plan.get("verification_steps") and all(
        item.get("status") == "Pass" for item in plan["verification_steps"]
    ):
        plan["status"] = "Verified"
    elif plan.get("status") == "Verified":
        plan["status"] = "Implemented"
    return result

def approve_remediation_plan(store: dict[str, Any], finding_id: str, *,
    reviewer: str, note: str, approved_at: datetime | None = None) -> dict[str, Any]:
    result = json.loads(json.dumps(store))
    plan = result.get("remediation_plans", {}).get(finding_id)
    if not plan:
        raise ValueError("No remediation plan exists for this finding.")
    if not reviewer.strip() or not note.strip():
        raise ValueError("Approving reviewer and note are required.")
    if not plan.get("evidence"):
        raise ValueError("At least one evidence record is required before approval.")
    checks = plan.get("verification_steps", [])
    if not checks or any(item.get("status") != "Pass" for item in checks):
        raise ValueError("Every verification step must pass before approval.")
    timestamp = _stamp(approved_at)
    approval = {"approved": True, "reviewer": reviewer.strip(),
                "approved_at": timestamp, "note": note.strip()}
    plan["approval"] = approval
    plan["status"] = "Verified"
    plan["updated_at"] = timestamp
    _event(result, finding_id, "remediation_plan_approved", reviewer.strip(),
           {"approval": {"previous": {"approved": False}, "new": approval}}, timestamp)
    return result
