"""Reviewer-gated implementation planning for confirmed regulatory changes.

This module creates draft tasks from comparison and source-linked impact evidence.
It never edits executable validation profiles or activates rule changes.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

PLAN_SCHEMA_VERSION = 1
TASK_STATUSES = {
    "Proposed", "Assigned", "In Progress", "Ready for Review",
    "Approved", "Rejected",
}
CATEGORY_TASKS = {
    "effective_date_change": ("effective_date_review", "Review effective-date and transition handling"),
    "controlled_vocabulary_change": ("controlled_vocabulary_review", "Review controlled-vocabulary package and value mappings"),
    "lifecycle_rule_change": ("lifecycle_semantics_review", "Review version-specific lifecycle semantics"),
    "modified_validation_criterion": ("validation_rule_review", "Review candidate validation rule and regression coverage"),
    "new_requirement_candidate": ("new_rule_assessment", "Assess candidate new requirement and whether a rule is needed"),
    "withdrawn_requirement_candidate": ("withdrawal_assessment", "Verify official withdrawal and plan rule retirement"),
    "removed_requirement_text": ("removed_text_assessment", "Verify whether removed normative text changes an existing requirement"),
    "guidance_or_clarification_change": ("guidance_review", "Review guidance change and any affected implementation notes"),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_implementation_plan(
    comparison_reference: dict[str, Any],
    impact_assessment: dict[str, Any],
    *,
    plan_id: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    """Build proposed tasks by intersecting diff evidence with impact traceability."""
    semantic = comparison_reference.get("semantic_classification") or {}
    classified = semantic.get("classifications") or []
    impact_rules = impact_assessment.get("candidate_rule_impacts") or []
    rules_by_id: dict[str, list[dict[str, Any]]] = {}
    for item in impact_rules:
        rule_id = str(item.get("rule_id") or "")
        if rule_id:
            rules_by_id.setdefault(rule_id, []).append(item)

    tasks = []
    seen = set()
    for hunk in classified:
        hunk_index = int(hunk.get("hunk_index", 0))
        rule_ids = [str(value) for value in hunk.get("candidate_rule_ids", [])]
        for candidate in hunk.get("classifications", []):
            category = candidate.get("category", "")
            mapping = CATEGORY_TASKS.get(category)
            if mapping is None:
                continue
            task_kind, title = mapping
            linked_rules = [value for value in rule_ids if value in rules_by_id]
            # Keep an unlinked assessment task when a candidate criterion is not
            # in the curated impact map. Never invent a profile or rule target.
            targets = linked_rules or (rule_ids if rule_ids else [""])
            for rule_id in targets:
                linked_records = rules_by_id.get(rule_id, [])
                profiles = sorted({
                    str(item.get("profile_id")) for item in linked_records
                    if item.get("profile_id")
                })
                key = (hunk_index, task_kind, rule_id)
                if key in seen:
                    continue
                seen.add(key)
                tasks.append({
                    "task_id": f"TASK-{uuid4().hex[:10].upper()}",
                    "hunk_index": hunk_index,
                    "category": category,
                    "task_kind": task_kind,
                    "title": title,
                    "candidate_rule_id": rule_id or None,
                    "candidate_profiles": profiles,
                    "authority": sorted({
                        str(item.get("authority")) for item in linked_records
                        if item.get("authority")
                    }),
                    "evidence": deepcopy(candidate.get("evidence", [])),
                    "source_ids": sorted({
                        str(source_id)
                        for item in linked_records
                        for source_id in item.get("source_ids", [])
                    } | set(
                        [str(impact_assessment["source_id"])]
                        if not rule_id and impact_assessment.get("source_id") else []
                    )),
                    "owner": "",
                    "target_date": None,
                    "status": "Proposed",
                    "regression_checks": [],
                    "approval": None,
                    "history": [{
                        "event": "proposed",
                        "actor": "system",
                        "occurred_at": created_at or _now(),
                        "note": "Generated from comparison evidence and source-linked candidate impact.",
                    }],
                })

    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "plan_id": plan_id or f"PLAN-{uuid4().hex[:12].upper()}",
        "created_at": created_at or _now(),
        "updated_at": created_at or _now(),
        "status": "Draft",
        "comparison_id": comparison_reference.get("comparison_id", ""),
        "source_id": impact_assessment.get("source_id", ""),
        "source_title": impact_assessment.get("source_title", ""),
        "tasks": tasks,
        "activation": {
            "activated": False,
            "activated_at": None,
            "activated_by": None,
            "note": "Validation profiles are not modified by this planner.",
        },
        "limitations": [
            "Tasks are proposals, not confirmed regulatory obligations.",
            "A source-linked rule or profile is a candidate impact, not proof of applicability.",
            "Regression outcomes are reviewer-entered records; this planner does not execute tests.",
            "Approval does not activate or modify validation rules or profiles.",
        ],
    }


def assign_task(plan: dict[str, Any], task_id: str, owner: str,
                target_date: str, actor: str, note: str = "",
                updated_at: str | None = None) -> dict[str, Any]:
    if not owner.strip() or not actor.strip():
        raise ValueError("Task owner and acting reviewer are required.")
    try:
        date.fromisoformat(target_date)
    except (TypeError, ValueError) as exc:
        raise ValueError("Target date must use YYYY-MM-DD.") from exc
    task = _get_task(plan, task_id)
    if task["status"] in {"Approved", "Rejected"}:
        raise ValueError("Approved or rejected tasks are locked.")
    previous = {"owner": task["owner"], "target_date": task["target_date"]}
    task["owner"] = owner.strip()
    task["target_date"] = target_date
    task["status"] = "Assigned"
    _record(task, "assigned", actor, note or "Owner and target date assigned.",
            previous, {"owner": task["owner"], "target_date": target_date}, updated_at)
    _refresh_plan(plan, updated_at)
    return task


def update_task_status(plan: dict[str, Any], task_id: str, status: str,
                       actor: str, note: str = "",
                       updated_at: str | None = None) -> dict[str, Any]:
    if status not in TASK_STATUSES - {"Approved"}:
        raise ValueError(f"Unsupported task status: {status}.")
    task = _get_task(plan, task_id)
    if task["status"] in {"Approved", "Rejected"}:
        raise ValueError("Approved or rejected tasks are locked.")
    if status in {"Assigned", "In Progress"} and (
        not task.get("owner") or not task.get("target_date")
    ):
        raise ValueError("Assign an owner and target date before progressing the task.")
    previous = task["status"]
    task["status"] = status
    _record(task, "status_changed", actor, note, previous, status, updated_at)
    _refresh_plan(plan, updated_at)
    return task


def record_regression_check(plan: dict[str, Any], task_id: str, *,
                            suite: str, outcome: str, run_reference: str,
                            recorded_by: str, note: str = "",
                            recorded_at: str | None = None) -> dict[str, Any]:
    if outcome not in {"Pass", "Fail"}:
        raise ValueError("Regression outcome must be Pass or Fail.")
    if not all(str(value).strip() for value in (suite, run_reference, recorded_by)):
        raise ValueError("Test suite, run reference and recorder are required.")
    task = _get_task(plan, task_id)
    if task["status"] in {"Approved", "Rejected"}:
        raise ValueError("Approved or rejected tasks are locked.")
    if not task.get("owner"):
        raise ValueError("Assign a task owner before recording regression evidence.")
    check = {
        "check_id": f"TEST-{uuid4().hex[:10].upper()}",
        "suite": suite.strip(),
        "outcome": outcome,
        "run_reference": run_reference.strip(),
        "recorded_by": recorded_by.strip(),
        "note": note.strip(),
        "recorded_at": recorded_at or _now(),
    }
    task.setdefault("regression_checks", []).append(check)
    if outcome == "Fail":
        task["status"] = "In Progress"
    elif task["status"] in {"Assigned", "In Progress"}:
        task["status"] = "Ready for Review"
    _record(task, "regression_recorded", recorded_by, note,
            None, check, recorded_at)
    _refresh_plan(plan, recorded_at)
    return check


def approve_task(plan: dict[str, Any], task_id: str, reviewer: str,
                 note: str, approved_at: str | None = None) -> dict[str, Any]:
    task = _get_task(plan, task_id)
    if not reviewer.strip() or not note.strip():
        raise ValueError("Approving reviewer and approval note are required.")
    if task["status"] in {"Approved", "Rejected"}:
        raise ValueError("Task is already locked.")
    checks = task.get("regression_checks", [])
    if not checks or checks[-1].get("outcome") != "Pass":
        raise ValueError("A latest passing regression check is required for approval.")
    if not task.get("owner") or not task.get("target_date"):
        raise ValueError("An assigned owner and target date are required.")
    task["status"] = "Approved"
    task["approval"] = {
        "reviewer": reviewer.strip(), "note": note.strip(),
        "approved_at": approved_at or _now(),
        "based_on_check_id": checks[-1]["check_id"],
    }
    _record(task, "approved", reviewer, note, "Ready for Review", "Approved", approved_at)
    _refresh_plan(plan, approved_at)
    return task


def set_plan_status(plan: dict[str, Any], status: str, reviewer: str,
                    note: str, updated_at: str | None = None) -> dict[str, Any]:
    if status not in {"Draft", "In Progress", "Ready for Review", "Approved", "Rejected"}:
        raise ValueError(f"Unsupported plan status: {status}.")
    if not reviewer.strip() or not note.strip():
        raise ValueError("Reviewer and note are required for a plan status change.")
    tasks = plan.get("tasks", [])
    if status == "In Progress" and not any(task["status"] in {"Assigned", "In Progress"} for task in tasks):
        raise ValueError("Assign at least one task before starting the plan.")
    if status == "Ready for Review" and (
        not tasks or any(task["status"] not in {"Approved"} for task in tasks)
    ):
        raise ValueError("Every task must be approved before the plan can be reviewed as complete.")
    if status == "Approved" and (
        not tasks or any(task["status"] != "Approved" for task in tasks)
    ):
        raise ValueError("Every task must have reviewer approval before plan approval.")
    previous = plan["status"]
    plan["status"] = status
    plan.setdefault("history", []).append({
        "event": "plan_status_changed", "actor": reviewer.strip(),
        "occurred_at": updated_at or _now(), "previous": previous,
        "new": status, "note": note.strip(),
    })
    _refresh_plan(plan, updated_at)
    return plan


def _get_task(plan: dict[str, Any], task_id: str) -> dict[str, Any]:
    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        raise ValueError("Unsupported implementation plan schema.")
    task = next((item for item in plan.get("tasks", [])
                 if item.get("task_id") == task_id), None)
    if task is None:
        raise KeyError(f"Unknown implementation task: {task_id}.")
    return task


def _record(task: dict[str, Any], event: str, actor: str, note: str,
            previous: Any, new: Any, occurred_at: str | None) -> None:
    task.setdefault("history", []).append({
        "event": event, "actor": actor.strip(),
        "occurred_at": occurred_at or _now(),
        "previous": deepcopy(previous), "new": deepcopy(new),
        "note": note.strip(),
    })


def _refresh_plan(plan: dict[str, Any], updated_at: str | None) -> None:
    plan["updated_at"] = updated_at or _now()
    tasks = plan.get("tasks", [])
    if tasks and all(item["status"] == "Approved" for item in tasks):
        plan["status"] = "Ready for Review"
    elif any(item["status"] in {"Assigned", "In Progress", "Ready for Review"} for item in tasks):
        plan["status"] = "In Progress"
