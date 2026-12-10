"""Controlled, versioned authoring for proposed regulatory validation rules.

Drafts are stored outside the repository and active profiles. Approval creates
an exportable patch; it never edits or activates a profile.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import difflib
import json
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

import yaml

STUDIO_SCHEMA_VERSION = 1
DRAFT_STATUSES = {"Draft", "In Review", "Approved", "Rejected"}
RULE_STATUSES = {
    "implemented_generic", "implemented_independent_precheck",
    "planned", "not_implemented", "reference_only",
}
SEVERITIES = {"ERROR", "WARNING", "INFO"}


def default_studio_path() -> Path:
    return Path.home() / ".open-ectd-validator" / "rule-studio" / "studio.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def empty_studio() -> dict[str, Any]:
    return {"schema_version": STUDIO_SCHEMA_VERSION, "drafts": []}


def load_studio(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path or default_studio_path())
    if not target.exists():
        return empty_studio()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load rule studio workspace: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != STUDIO_SCHEMA_VERSION:
        raise ValueError("Unsupported rule studio workspace schema.")
    if not isinstance(data.get("drafts"), list):
        raise ValueError("Rule studio drafts must be a list.")
    ids = [item.get("draft_id") for item in data["drafts"] if isinstance(item, dict)]
    if len(ids) != len(data["drafts"]) or len(ids) != len(set(ids)):
        raise ValueError("Rule studio contains malformed or duplicate draft IDs.")
    return data


def save_studio(studio: dict[str, Any], path: str | Path | None = None) -> Path:
    if studio.get("schema_version") != STUDIO_SCHEMA_VERSION:
        raise ValueError("Unsupported rule studio workspace schema.")
    target = Path(path or default_studio_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(studio, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(target)
    return target


def _draft(studio: dict[str, Any], draft_id: str) -> dict[str, Any]:
    if studio.get("schema_version") != STUDIO_SCHEMA_VERSION:
        raise ValueError("Unsupported rule studio workspace schema.")
    item = next((x for x in studio.get("drafts", []) if x.get("draft_id") == draft_id), None)
    if item is None:
        raise KeyError(f"Unknown rule draft: {draft_id}")
    return item


def validate_rule_draft(draft: dict[str, Any], profile_directory: str | Path | None = None) -> list[str]:
    """Return validation errors; YAML parsing is always safe_load, never execution."""
    errors: list[str] = []
    required = ("profile_path", "profile_id", "authority", "ectd_version",
                "rule_id", "title", "description", "status", "regulatory_criterion",
                "severity", "source_ids", "rationale", "author")
    for key in required:
        if key not in draft or draft[key] is None or (isinstance(draft[key], str) and not draft[key].strip()):
            errors.append(f"Required field is missing: {key}.")
    if errors:
        return errors
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{1,79}", str(draft["rule_id"])):
        errors.append("Rule ID must use 2-80 uppercase letters, digits, dots, underscores or hyphens.")
    if draft["status"] not in RULE_STATUSES:
        errors.append(f"Unsupported rule status: {draft['status']}.")
    if draft["severity"] not in SEVERITIES:
        errors.append("Severity must be ERROR, WARNING or INFO.")
    executable_rule = draft.get("executable_rule")
    if executable_rule is not None:
        from .regression_lab import validate_executable_rule
        errors.extend(validate_executable_rule(executable_rule))
        if isinstance(executable_rule, dict) and executable_rule.get("rule_id", draft["rule_id"]) != draft["rule_id"]:
            errors.append("Executable rule ID must match the draft rule ID.")
    if not isinstance(draft["regulatory_criterion"], bool):
        errors.append("regulatory_criterion must be a boolean.")
    if not isinstance(draft["source_ids"], list) or not draft["source_ids"] or any(
        not isinstance(x, str) or not x.strip() for x in draft["source_ids"]
    ):
        errors.append("At least one non-empty source ID is required.")
    proposed_sources = draft.get("proposed_sources", {})
    if not isinstance(proposed_sources, dict):
        errors.append("proposed_sources must be a mapping.")
        proposed_sources = {}
    for source_id, source in proposed_sources.items():
        if not isinstance(source_id, str) or not isinstance(source, dict):
            errors.append("Each proposed source must be a named mapping.")
            continue
        if not all(isinstance(source.get(k), str) and source[k].strip()
                   for k in ("title", "version", "url")):
            errors.append(f"Proposed source {source_id!r} requires title, version and URL.")
        elif not source["url"].startswith(("https://", "http://")):
            errors.append(f"Proposed source {source_id!r} must use HTTP(S).")
    if isinstance(draft["source_ids"], list):
        known = set(proposed_sources)
        try:
            from .profiles import load_profile
            root = Path(profile_directory) if profile_directory else Path(__file__).resolve().parents[2] / "profiles"
            profile = load_profile(root / str(draft["profile_path"]))
            if profile.profile_id != draft["profile_id"]:
                errors.append("Selected profile ID does not match the profile file.")
            known.update(profile.sources)
            existing = next((r for r in profile.rules if r.rule_id == draft["rule_id"]), None)
            draft["change_kind"] = "update" if existing else "new"
        except (OSError, ValueError) as exc:
            errors.append(f"Cannot validate against selected profile: {exc}")
        unknown = sorted(set(draft["source_ids"]) - known)
        if unknown:
            errors.append("Unknown source IDs: " + ", ".join(unknown))
    return errors


def parse_rule_yaml(text: str, profile_directory: str | Path | None = None) -> dict[str, Any]:
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("Rule YAML must contain one mapping.")
    errors = validate_rule_draft(value, profile_directory)
    if errors:
        raise ValueError("\n".join(errors))
    return value


def create_rule_draft(studio: dict[str, Any], draft: dict[str, Any],
                      profile_directory: str | Path | None = None,
                      created_at: str | None = None) -> dict[str, Any]:
    payload = deepcopy(draft)
    errors = validate_rule_draft(payload, profile_directory)
    if errors:
        raise ValueError("\n".join(errors))
    timestamp = created_at or _now()
    payload.update({
        "draft_id": f"RULE-{uuid4().hex[:12].upper()}",
        "version": 1, "draft_status": "Draft",
        "created_at": timestamp, "updated_at": timestamp,
        "history": [{"version": 1, "actor": payload["author"],
                     "occurred_at": timestamp, "event": "created"}],
        "regression_spec": payload.get("regression_spec") or default_regression_spec(payload),
        "regression_runs": [], "approval": None,
    })
    studio.setdefault("drafts", []).append(payload)
    return payload


def update_rule_draft(studio: dict[str, Any], draft_id: str,
                      changes: dict[str, Any], actor: str,
                      profile_directory: str | Path | None = None,
                      updated_at: str | None = None) -> dict[str, Any]:
    item = _draft(studio, draft_id)
    if item["draft_status"] in {"Approved", "Rejected"}:
        raise ValueError("Approved or rejected drafts are locked; fork a new revision.")
    if item["draft_status"] == "In Review":
        raise ValueError("Draft is in review; withdraw it to Draft before editing.")
    if not actor.strip():
        raise ValueError("Change author is required.")
    protected = {"draft_id", "version", "history", "created_at", "updated_at",
                 "draft_status", "approval", "regression_runs"}
    if protected.intersection(changes):
        raise ValueError("System-managed draft fields cannot be edited.")
    candidate = deepcopy(item)
    candidate.update(deepcopy(changes))
    errors = validate_rule_draft(candidate, profile_directory)
    if errors:
        raise ValueError("\n".join(errors))
    previous_version = item["version"]
    item.update(deepcopy(changes))
    item["change_kind"] = candidate.get("change_kind", item.get("change_kind", "new"))
    item["version"] = previous_version + 1
    item["updated_at"] = updated_at or _now()
    item["regression_spec"] = item.get("regression_spec") or default_regression_spec(item)
    item["regression_runs"] = []
    item["approval"] = None
    item["history"].append({
        "version": item["version"], "actor": actor.strip(),
        "occurred_at": item["updated_at"], "event": "revised",
        "changed_fields": sorted(changes),
    })
    return item


def fork_rule_draft(studio: dict[str, Any], draft_id: str, author: str,
                    created_at: str | None = None) -> dict[str, Any]:
    original = _draft(studio, draft_id)
    clone = {k: deepcopy(v) for k, v in original.items()
             if k not in {"draft_id", "version", "draft_status", "created_at",
                          "updated_at", "history", "regression_runs", "approval"}}
    clone["author"] = author
    return create_rule_draft(studio, clone, created_at=created_at)


def compare_rule_draft(draft: dict[str, Any],
                       profile_directory: str | Path | None = None) -> dict[str, Any]:
    from .profiles import load_profile
    root = Path(profile_directory) if profile_directory else Path(__file__).resolve().parents[2] / "profiles"
    profile = load_profile(root / draft["profile_path"])
    existing = next((r for r in profile.rules if r.rule_id == draft["rule_id"]), None)
    current = None if existing is None else {
        "rule_id": existing.rule_id, "title": existing.title,
        "status": existing.status, "regulatory_criterion": existing.regulatory_criterion,
        "description": existing.description, "source_ids": list(existing.source_ids),
    }
    proposed = {key: deepcopy(draft.get(key)) for key in (
        "rule_id", "title", "status", "regulatory_criterion",
        "description", "source_ids", "severity", "rationale", "executable_rule",
    )}
    keys = sorted(set(current or {}) | set(proposed))
    changes = [{"field": key, "current": (current or {}).get(key),
                "proposed": proposed.get(key)}
               for key in keys if (current or {}).get(key) != proposed.get(key)]
    return {"profile_id": profile.profile_id, "rule_id": draft["rule_id"],
            "change_kind": "update" if current else "new",
            "current": current, "proposed": proposed, "changes": changes}


def default_regression_spec(draft: dict[str, Any]) -> dict[str, Any]:
    rule_id = draft.get("rule_id", "RULE-NEW")
    return {"schema_version": 1, "rule_id": rule_id, "cases": [
        {"case_id": f"{rule_id}-POS", "purpose": "Positive fixture: compliant input",
         "expected": "Pass", "fixture_required": True},
        {"case_id": f"{rule_id}-NEG", "purpose": "Negative fixture: targeted violation",
         "expected": "Fail", "fixture_required": True},
        {"case_id": f"{rule_id}-SCOPE", "purpose": "Boundary fixture: outside declared rule scope",
         "expected": "Not applicable", "fixture_required": True},
    ]}


def set_regression_spec(studio: dict[str, Any], draft_id: str,
                        cases: list[dict[str, Any]], actor: str) -> dict[str, Any]:
    item = _draft(studio, draft_id)
    if item["draft_status"] in {"Approved", "Rejected", "In Review"}:
        raise ValueError("Regression specifications are locked during review or after decision.")
    if not cases or any(not isinstance(x, dict) or not x.get("case_id")
                        or x.get("expected") not in {"Pass", "Fail", "Not applicable"}
                        for x in cases):
        raise ValueError("Each regression case needs an ID and expected Pass, Fail or Not applicable.")
    if len({x["case_id"] for x in cases}) != len(cases):
        raise ValueError("Regression case IDs must be unique.")
    item["version"] += 1
    item["regression_spec"] = {"schema_version": 1, "rule_id": item["rule_id"],
                               "cases": deepcopy(cases)}
    item["regression_runs"] = []
    item["approval"] = None
    item["updated_at"] = _now()
    item["history"].append({"version": item["version"], "actor": actor,
                            "occurred_at": item["updated_at"],
                            "event": "regression_spec_updated"})
    return item["regression_spec"]


def record_studio_regression(studio: dict[str, Any], draft_id: str, *,
                             outcome: str, run_reference: str,
                             recorded_by: str, note: str = "",
                             recorded_at: str | None = None) -> dict[str, Any]:
    item = _draft(studio, draft_id)
    if item["draft_status"] in {"Approved", "Rejected", "In Review"}:
        raise ValueError("Regression records are locked during review or after a final decision.")
    if outcome not in {"Pass", "Fail"} or not run_reference.strip() or not recorded_by.strip():
        raise ValueError("Regression requires Pass/Fail, a run reference and recorder.")
    result = {"outcome": outcome, "run_reference": run_reference.strip(),
              "recorded_by": recorded_by.strip(), "note": note.strip(),
              "recorded_at": recorded_at or _now(),
              "draft_version": item["version"]}
    item.setdefault("regression_runs", []).append(result)
    item["updated_at"] = result["recorded_at"]
    item["history"].append({"version": item["version"], "actor": recorded_by.strip(),
                            "occurred_at": result["recorded_at"],
                            "event": "regression_recorded", "outcome": outcome,
                            "run_reference": run_reference.strip()})
    return result


def submit_rule_for_review(studio: dict[str, Any], draft_id: str, actor: str) -> dict[str, Any]:
    item = _draft(studio, draft_id)
    if item["draft_status"] != "Draft":
        raise ValueError("Only Draft rules can be submitted for review.")
    if not actor.strip():
        raise ValueError("Submitting author is required.")
    if not item.get("regression_runs") or item["regression_runs"][-1]["outcome"] != "Pass" or item["regression_runs"][-1]["draft_version"] != item["version"]:
        raise ValueError("A passing regression record for the current draft version is required.")
    item["draft_status"] = "In Review"
    item["updated_at"] = _now()
    item["history"].append({"version": item["version"], "actor": actor.strip(),
                            "occurred_at": item["updated_at"], "event": "submitted_for_review"})
    return item


def decide_rule_review(studio: dict[str, Any], draft_id: str, *,
                       decision: str, reviewer: str, note: str,
                       decided_at: str | None = None) -> dict[str, Any]:
    item = _draft(studio, draft_id)
    if item["draft_status"] != "In Review":
        raise ValueError("Only rules In Review can receive a decision.")
    if decision not in {"Approved", "Rejected"} or not reviewer.strip() or not note.strip():
        raise ValueError("Decision, independent reviewer and review note are required.")
    if reviewer.strip().casefold() == item["author"].strip().casefold():
        raise ValueError("The author cannot approve or reject their own rule draft.")
    if not item.get("regression_runs") or item["regression_runs"][-1]["outcome"] != "Pass" or item["regression_runs"][-1]["draft_version"] != item["version"]:
        raise ValueError("The latest regression record must pass for the current draft version.")
    item["draft_status"] = decision
    item["approval"] = {"decision": decision, "reviewer": reviewer.strip(),
                        "note": note.strip(), "decided_at": decided_at or _now(),
                        "draft_version": item["version"]}
    item["updated_at"] = item["approval"]["decided_at"]
    item["history"].append({"version": item["version"], "actor": reviewer.strip(),
                            "occurred_at": item["updated_at"], "event": decision.lower(),
                            "note": note.strip()})
    return item


def export_approved_profile_patch(draft: dict[str, Any],
                                  destination: str | Path | None = None) -> str:
    if draft.get("draft_status") != "Approved" or not draft.get("approval"):
        raise ValueError("Only reviewer-approved rule drafts can be exported.")
    if draft["approval"].get("draft_version") != draft.get("version"):
        raise ValueError("Approval does not match the current draft version.")
    patch = {
        "patch_schema_version": 1,
        "profile_path": draft["profile_path"],
        "profile_id": draft["profile_id"],
        "rule_change": "update" if draft.get("change_kind") == "update" else "new",
        "rule": {key: deepcopy(draft[key]) for key in (
            "rule_id", "title", "status", "regulatory_criterion",
            "description", "source_ids"
        )},
        "executable_rule": deepcopy(draft.get("executable_rule")),
        "severity": draft["severity"],
        "rationale": draft["rationale"],
        "proposed_sources": deepcopy(draft.get("proposed_sources", {})),
        "regression_spec": deepcopy(draft["regression_spec"]),
        "approval": deepcopy(draft["approval"]),
        "release_note": "Export only. This patch has not been applied to an active profile.",
    }
    rendered = yaml.safe_dump(patch, sort_keys=False, allow_unicode=True)
    if destination is not None:
        Path(destination).write_text(rendered, encoding="utf-8")
    return rendered
