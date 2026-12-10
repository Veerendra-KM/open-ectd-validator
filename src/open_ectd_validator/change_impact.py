"""Traceable regulatory change register and source-linked impact assessment.

The engine does not scrape regulator websites or infer legal effect. It assesses
explicit source references in the curated knowledge base and YAML profiles.
A human reviewer must confirm applicability, interpretation and required action.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
import json
from pathlib import Path
from uuid import uuid4
from typing import Any

import yaml

SCHEMA_VERSION = 1
CHANGE_STATUSES = {
    "New", "Under Review", "Impact Assessed", "Action Required",
    "Implemented", "Closed", "Not Applicable",
}
CHANGE_TYPES = {
    "New specification", "Specification revision", "Validation criteria update",
    "Controlled vocabulary update", "Guidance update", "Implementation date change",
    "Clarification", "Withdrawal", "Other",
}


def default_change_register_path() -> Path:
    """Return the user-level register path, outside all submission packages."""
    return Path.home() / ".open-ectd-validator" / "regulatory-changes" / "changes.json"


def empty_change_register() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "events": []}


def load_change_register(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path or default_change_register_path())
    if not target.exists():
        return empty_change_register()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read regulatory change register: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported or invalid regulatory change register schema.")
    if not isinstance(data.get("events"), list):
        raise ValueError("Regulatory change register events must be a list.")
    seen = set()
    for event in data["events"]:
        if not isinstance(event, dict) or not event.get("event_id"):
            raise ValueError("Every regulatory change event requires an event_id.")
        if event["event_id"] in seen:
            raise ValueError("Regulatory change register contains duplicate event IDs.")
        seen.add(event["event_id"])
        if event.get("status") not in CHANGE_STATUSES:
            raise ValueError(f"Invalid change status for {event['event_id']}.")
    return data


def save_change_register(register: dict[str, Any],
                         path: str | Path | None = None) -> Path:
    if register.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported regulatory change register schema.")
    if not isinstance(register.get("events"), list):
        raise ValueError("Regulatory change register events must be a list.")
    target = Path(path or default_change_register_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        json.dumps(register, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    temporary.replace(target)
    return target


def _validate_date(value: str | None, field: str) -> str | None:
    if value is None or not str(value).strip():
        return None
    normalized = str(value).strip()
    try:
        date.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{field} must use YYYY-MM-DD.") from exc
    return normalized


def create_change_event(*, authority: str, source_id: str, title: str,
                        change_type: str, summary: str, source_url: str,
                        published_date: str | None = None,
                        effective_date: str | None = None,
                        previous_version: str = "", new_version: str = "",
                        affected_versions: list[str] | None = None,
                        event_id: str | None = None,
                        recorded_at: str | None = None) -> dict[str, Any]:
    """Create a validated change record. Source identity must be explicit."""
    required = {
        "authority": authority, "source_id": source_id, "title": title,
        "summary": summary, "source_url": source_url,
    }
    missing = [key for key, value in required.items() if not str(value).strip()]
    if missing:
        raise ValueError(f"Required change fields are missing: {', '.join(missing)}.")
    if change_type not in CHANGE_TYPES:
        raise ValueError(f"Unsupported change type: {change_type}.")
    if not source_url.startswith(("https://", "http://")):
        raise ValueError("Source URL must be an HTTP(S) URL.")
    versions = sorted({str(value).strip() for value in (affected_versions or [])
                       if str(value).strip()})
    return {
        "event_id": event_id or f"REG-{uuid4().hex[:12].upper()}",
        "authority": authority.strip(),
        "source_id": source_id.strip(),
        "title": title.strip(),
        "change_type": change_type,
        "summary": summary.strip(),
        "source_url": source_url.strip(),
        "published_date": _validate_date(published_date, "Published date"),
        "effective_date": _validate_date(effective_date, "Effective date"),
        "previous_version": previous_version.strip(),
        "new_version": new_version.strip(),
        "affected_versions": versions,
        "recorded_at": recorded_at or datetime.now(timezone.utc).isoformat(),
        "status": "New",
        "impact_assessment": None,
        "review_notes": [],
    }


def add_change_event(register: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    if register.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported regulatory change register schema.")
    if any(item.get("event_id") == event.get("event_id") for item in register["events"]):
        raise ValueError(f"Change event already exists: {event.get('event_id')}.")
    if event.get("status") not in CHANGE_STATUSES:
        raise ValueError("Change event has an invalid status.")
    register["events"].append(deepcopy(event))
    register["events"].sort(key=lambda item: (
        item.get("effective_date") or "9999-12-31",
        item.get("published_date") or "9999-12-31",
        item.get("event_id") or "",
    ))
    return event


def update_change_status(register: dict[str, Any], event_id: str, status: str,
                         reviewer: str, note: str,
                         updated_at: str | None = None) -> dict[str, Any]:
    if status not in CHANGE_STATUSES:
        raise ValueError(f"Unsupported change status: {status}.")
    if not reviewer.strip() or not note.strip():
        raise ValueError("Reviewer and review note are required for a status change.")
    event = next((item for item in register["events"]
                  if item.get("event_id") == event_id), None)
    if event is None:
        raise KeyError(f"Unknown change event: {event_id}.")
    previous = event["status"]
    event["status"] = status
    event.setdefault("review_notes", []).append({
        "reviewer": reviewer.strip(), "note": note.strip(),
        "previous_status": previous, "new_status": status,
        "occurred_at": updated_at or datetime.now(timezone.utc).isoformat(),
    })
    return event


def _walk_source_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        found.update(str(item) for item in value.get("source_ids", []))
        for child in value.values():
            found.update(_walk_source_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_walk_source_ids(child))
    return found


def _profile_records(profile_directory: str | Path | None,
                     knowledge_sources: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if profile_directory is None:
        return []
    directory = Path(profile_directory)
    records = []
    canonical_by_url = {
        str(value.get("url", "")).rstrip("/"): key
        for key, value in (knowledge_sources or {}).items() if value.get("url")
    }
    if not directory.is_dir():
        return records
    for path in sorted(directory.glob("*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError):
            continue
        if not isinstance(data, dict):
            continue
        profile_sources = data.get("sources", {})
        source_aliases = {}
        for alias, source_record in profile_sources.items():
            if isinstance(source_record, dict):
                canonical = canonical_by_url.get(str(source_record.get("url", "")).rstrip("/"))
                if canonical:
                    source_aliases[alias] = canonical
        for rule in data.get("rules", []):
            if isinstance(rule, dict):
                canonical_ids = {
                    source_aliases.get(item, item) for item in rule.get("source_ids", [])
                }
                records.append({
                    "profile_id": data.get("profile_id", path.stem),
                    "profile_name": data.get("name", path.stem),
                    "authority": data.get("authority", ""),
                    "ectd_version": str(data.get("ectd_version", "")),
                    "rule_id": rule.get("rule_id", ""),
                    "title": rule.get("title", ""),
                    "status": rule.get("status", "unknown"),
                    "source_ids": sorted(canonical_ids),
                })
    return records


def assess_change_impact(event: dict[str, Any], knowledge_base: dict[str, Any] | None = None,
                         profile_directory: str | Path | None = None) -> dict[str, Any]:
    """Match an event's explicit source ID to curated terms, rules, criteria and profiles.

    The matching is traceability-based, not semantic web discovery. It deliberately
    reports candidate impact for human review and never assigns a legal severity.
    """
    from .knowledge_base import load_knowledge_base

    kb = knowledge_base or load_knowledge_base()
    source_id = str(event.get("source_id") or "")
    source = kb.get("sources", {}).get(source_id)
    if source is None:
        raise ValueError(f"Unknown knowledge-base source ID: {source_id}.")
    candidates = []
    for relationship in kb.get("rule_relationships", []):
        if source_id in relationship.get("source_ids", []):
            candidates.append({
                "rule_id": relationship["rule_id"],
                "title": relationship.get("title") or relationship["rule_id"],
                "kind": "knowledge_base_rule_relationship",
                "authority": relationship.get("authority", ""),
                "source_ids": [source_id],
                "status": "traceability_linked",
            })
    for criterion in kb.get("criteria", []):
        if source_id in criterion.get("source_ids", []):
            candidates.append({
                "rule_id": criterion.get("id", criterion.get("criterion_id")),
                "title": criterion.get("title", ""),
                "kind": "regulatory_criterion",
                "authority": criterion.get("authority", ""),
                "source_ids": [source_id],
                "status": criterion.get("implementation_status", "catalogued"),
            })
    for profile_rule in _profile_records(profile_directory, kb.get("sources", {})):
        if source_id in profile_rule.get("source_ids", []):
            candidates.append({
                **profile_rule,
                "kind": "profile_rule",
                "source_ids": [source_id],
            })

    def matching_records(section: str, key: str) -> list[dict[str, Any]]:
        result = []
        for item in kb.get(section, []):
            if source_id in _walk_source_ids(item):
                result.append({
                    key: item.get(key, ""),
                    "title": item.get("preferred_term") or item.get("title") or item.get("operation") or "",
                    "source_ids": [source_id],
                })
        return result

    rules = {}
    for item in candidates:
        key = (item.get("rule_id", ""), item.get("profile_id", ""), item.get("kind", ""))
        rules[key] = item
    affected_versions = sorted(set(event.get("affected_versions") or []))
    return {
        "assessment_version": 1,
        "assessed_at": datetime.now(timezone.utc).isoformat(),
        "source_id": source_id,
        "source_title": source.get("title", ""),
        "source_version_in_knowledge_base": source.get("version", ""),
        "candidate_rule_impacts": sorted(rules.values(), key=lambda item: (
            item.get("profile_id", ""), item.get("rule_id", ""), item.get("kind", "")
        )),
        "affected_criteria": matching_records("criteria", "id"),
        "affected_terms": matching_records("terms", "id"),
        "affected_ctd_modules": matching_records("ctd_modules", "id"),
        "affected_lifecycle_operations": matching_records("lifecycle_operations", "id"),
        "affected_profiles": sorted({
            item["profile_id"] for item in rules.values() if item.get("profile_id")
        }),
        "affected_versions_entered_by_reviewer": affected_versions,
        "assessment_basis": "Explicit source-ID links in the local knowledge base and selected YAML profile catalogue.",
        "human_review_required": True,
        "limitations": [
            "A source match identifies candidate impact, not proof that a requirement changed.",
            "The engine does not fetch or monitor regulator websites automatically.",
            "The reviewer must compare the cited publication, versions, transition dates and applicability.",
            "No legal severity, compliance impact or implementation deadline is inferred.",
            "Profiles and the knowledge base may be incomplete or out of date.",
        ],
    }


def assess_portfolio_impact(event: dict[str, Any], projects: list[dict[str, Any]],
                           candidate_rule_impacts: list[dict[str, Any]]) -> dict[str, Any]:
    """Find potential authority-matched applications and historical snapshot evidence.

    Existing project metadata does not always carry eCTD/profile versions, so this
    reports version scope as unverified unless a version was explicitly registered.
    """
    authority = str(event.get("authority", "")).casefold()
    source_id = str(event.get("source_id", ""))
    cross_authority = authority == "ich" or source_id.startswith("ICH_")
    rule_ids = {
        str(item.get("rule_id")) for item in candidate_rule_impacts
        if item.get("rule_id")
    }

    def authority_matches(project_authority: str) -> bool:
        value = project_authority.casefold()
        if cross_authority:
            return bool(value and value != "unspecified")
        aliases = {
            "fda": ("fda", "united states", "us "),
            "ema": ("ema", "european union", "eu"),
            "health canada": ("health canada", "canada"),
            "tga": ("tga", "australia"),
            "pmda": ("pmda", "japan"),
        }
        for key, terms in aliases.items():
            if key in authority:
                return any(term in value for term in terms)
        return bool(authority and (authority in value or value in authority))

    application_rows = []
    historical_rows = []
    for project in projects:
        metadata = project.get("metadata") or {}
        project_authority = str(metadata.get("authority") or "")
        if not authority_matches(project_authority):
            continue
        reports = sorted(project.get("reports") or [],
                         key=lambda item: item.get("generated_at") or "")
        project_name = str(metadata.get("project") or metadata.get("project_id") or "")
        application = str(metadata.get("application") or "Unspecified")
        product = str(metadata.get("product") or "Unspecified")
        registered_version = str(
            metadata.get("ectd_version") or metadata.get("profile_version") or ""
        )
        affected_versions = event.get("affected_versions") or []
        version_match = (
            "Not constrained by entered version"
            if not affected_versions else
            ("Potential version match" if registered_version and any(
                registered_version.casefold() in item.casefold()
                or item.casefold() in registered_version.casefold()
                for item in affected_versions
            ) else "Unverified, project version not recorded" if not registered_version
                 else "Version not in reviewer-entered scope")
        )
        project_rule_hits = set()
        project_snapshot_hits = 0
        for report in reports:
            findings = report.get("findings", [])
            observed = sorted({
                str(item.get("rule_id")) for item in findings
                if item.get("rule_id") and str(item.get("rule_id")) in rule_ids
            })
            if observed:
                project_rule_hits.update(observed)
                project_snapshot_hits += 1
                historical_rows.append({
                    "project": project_name, "product": product,
                    "application": application, "authority": project_authority,
                    "generated_at": report.get("generated_at"),
                    "snapshot_path": report.get("_portfolio_snapshot_path", ""),
                    "snapshot_id": report.get("_portfolio_snapshot_id", ""),
                    "impacted_rule_ids_observed": observed,
                    "matching_finding_count": sum(
                        str(item.get("rule_id")) in set(observed) for item in findings
                    ),
                })
        application_rows.append({
            "project": project_name, "product": product,
            "application": application, "authority": project_authority,
            "snapshot_count": len(reports),
            "latest_snapshot": reports[-1].get("generated_at") if reports else None,
            "historical_snapshots_with_candidate_rules": project_snapshot_hits,
            "candidate_rule_ids_observed": sorted(project_rule_hits),
            "version_scope": version_match,
            "assessment": "Potential application impact, requires reviewer confirmation",
        })
    return {
        "candidate_applications": sorted(application_rows, key=lambda item: (
            item["authority"], item["application"], item["project"]
        )),
        "historical_submission_evidence": sorted(historical_rows, key=lambda item: (
            item.get("generated_at") or "", item["application"], item["project"]
        )),
        "matched_application_count": len(application_rows),
        "historical_snapshot_match_count": len(historical_rows),
        "scope_note": (
            "Applications are shortlisted by authority metadata. Historical evidence "
            "lists imported snapshots containing rule IDs linked to the changed source. "
            "Absence of a matching rule does not mean the application is unaffected. "
            "Project version must be recorded to confirm version applicability."
        ),
    }


def assess_and_store_change(register: dict[str, Any], event_id: str,
                            knowledge_base: dict[str, Any] | None = None,
                            profile_directory: str | Path | None = None,
                            projects: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    event = next((item for item in register.get("events", [])
                  if item.get("event_id") == event_id), None)
    if event is None:
        raise KeyError(f"Unknown change event: {event_id}.")
    assessment = assess_change_impact(event, knowledge_base, profile_directory)
    if projects is not None:
        assessment["portfolio_impact"] = assess_portfolio_impact(
            event, projects, assessment["candidate_rule_impacts"]
        )
    event["impact_assessment"] = assessment
    if event["status"] == "New":
        event["status"] = "Impact Assessed"
    return assessment
