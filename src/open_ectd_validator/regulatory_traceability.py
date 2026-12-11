"""Traceability from regulatory specification changes to submissions and evidence.

This local registry stores explicit links supplied or confirmed by reviewers. It
never infers legal applicability or declares an implementation complete.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any
import json
import os
import tempfile
import uuid

SCHEMA_VERSION = 1
IMPLEMENTATION_STATES = {"Not Assessed", "Not Applicable", "Planned", "In Progress", "Implemented", "Verified"}
DECISIONS = {"Pending", "Applicable", "Not Applicable", "Needs Assessment"}


def _now():
    return datetime.now(timezone.utc).isoformat()


def new_traceability_registry():
    return {"schema_version": SCHEMA_VERSION, "changes": [], "links": [],
            "implementation_evidence": [], "audit_events": []}


def validate_traceability_registry(registry):
    if not isinstance(registry, dict) or registry.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported regulatory traceability registry schema.")
    for section in ("changes", "links", "implementation_evidence", "audit_events"):
        if not isinstance(registry.get(section), list):
            raise ValueError(f"Traceability registry section {section!r} must be a list.")
    change_ids = [item.get("change_id") for item in registry["changes"]]
    if len(change_ids) != len(set(change_ids)):
        raise ValueError("Duplicate regulatory change IDs.")
    known = set(change_ids)
    for link in registry["links"]:
        if link.get("change_id") not in known:
            raise ValueError("Submission link references an unknown regulatory change.")
        if link.get("decision", "Pending") not in DECISIONS:
            raise ValueError("Unsupported applicability decision.")
        if link.get("implementation_status", "Not Assessed") not in IMPLEMENTATION_STATES:
            raise ValueError("Unsupported implementation status.")
    link_ids = {item.get("link_id") for item in registry["links"]}
    for evidence in registry["implementation_evidence"]:
        if evidence.get("link_id") not in link_ids:
            raise ValueError("Implementation evidence references an unknown submission link.")
    return registry


def load_traceability_registry(path):
    source = Path(path)
    if not source.exists():
        return new_traceability_registry()
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load regulatory traceability registry: {exc}") from exc
    return validate_traceability_registry(data)


def save_traceability_registry(registry, path):
    validate_traceability_registry(registry)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=destination.name, suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(registry, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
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


def register_regulatory_change(registry, comparison, *, authority, source_title,
                               source_reference="", old_version="", new_version="",
                               effective_date="", reviewer="", rationale="",
                               change_id=None):
    """Register a version comparison as source evidence, not a legal conclusion."""
    result = deepcopy(registry)
    comparison_id = str(comparison.get("comparison_id") or "").strip()
    if not comparison_id:
        raise ValueError("Specification comparison ID is required.")
    if not str(authority).strip() or not str(source_title).strip():
        raise ValueError("Authority and source title are required.")
    digest_material = "|".join([
        comparison_id, str(comparison.get("old_document", {}).get("sha256", "")),
        str(comparison.get("new_document", {}).get("sha256", "")),
        str(authority).strip(), str(source_title).strip(),
    ])
    fingerprint = sha256(digest_material.encode("utf-8")).hexdigest()
    existing = next((item for item in result["changes"]
                     if item.get("fingerprint") == fingerprint), None)
    if existing:
        return result, existing["change_id"], False
    identifier = change_id or f"REG-CHANGE-{uuid.uuid4().hex[:12].upper()}"
    item = {
        "change_id": identifier, "fingerprint": fingerprint,
        "comparison_id": comparison_id, "authority": str(authority).strip(),
        "source_title": str(source_title).strip(),
        "source_reference": str(source_reference).strip(),
        "old_version": str(old_version).strip(), "new_version": str(new_version).strip(),
        "effective_date_candidate": str(effective_date).strip(),
        "effective_date_verified": False,
        "old_document": deepcopy(comparison.get("old_document", {})),
        "new_document": deepcopy(comparison.get("new_document", {})),
        "summary": deepcopy(comparison.get("summary", {})),
        "candidate_identifiers": deepcopy(comparison.get("candidate_identifiers", {})),
        "knowledge_base_traceability": deepcopy(comparison.get("knowledge_base_traceability", [])),
        "semantic_classification": deepcopy(comparison.get("semantic_classification", {})),
        "review_status": "Pending human regulatory review",
        "reviewer": str(reviewer).strip(), "rationale": str(rationale).strip(),
        "created_at": _now(),
    }
    result["changes"].append(item)
    result["audit_events"].append({
        "event_id": uuid.uuid4().hex, "occurred_at": item["created_at"],
        "event_type": "regulatory_change_registered", "change_id": identifier,
        "actor": str(reviewer).strip() or "System",
        "details": {"comparison_id": comparison_id, "fingerprint": fingerprint},
    })
    return result, identifier, True


def link_change_to_submission(registry, change_id, *, project_id, product,
                              application, authority, document_id="",
                              document_path="", old_document_version="",
                              new_document_version="", sequence="", lifecycle_operation="",
                              impact_review_ids=None, decision="Pending",
                              decision_reviewer="", decision_rationale="",
                              implementation_status="Not Assessed", owner="",
                              target_date="", link_id=None):
    """Create a reviewer-confirmed traceability link to one application/document."""
    if decision not in DECISIONS:
        raise ValueError(f"Decision must be one of: {', '.join(sorted(DECISIONS))}")
    if implementation_status not in IMPLEMENTATION_STATES:
        raise ValueError("Unsupported implementation status.")
    required = (project_id, product, application, authority)
    if not all(str(value).strip() for value in required):
        raise ValueError("Project, product, application and authority are required.")
    if decision in {"Applicable", "Not Applicable"} and (
        not str(decision_reviewer).strip() or not str(decision_rationale).strip()
    ):
        raise ValueError("A reviewer and rationale are required for applicability decisions.")
    if target_date:
        from datetime import date
        try:
            date.fromisoformat(target_date)
        except ValueError as exc:
            raise ValueError("Target date must use YYYY-MM-DD.") from exc
    result = deepcopy(registry)
    if not any(item.get("change_id") == change_id for item in result["changes"]):
        raise KeyError(f"Unknown regulatory change: {change_id}")
    identity = (change_id, str(project_id).strip(), str(product).strip(),
                str(application).strip(), str(authority).strip(),
                str(document_id).strip(), str(new_document_version).strip())
    existing = next((item for item in result["links"] if (
        item.get("change_id"), item.get("project_id"), item.get("product"),
        item.get("application"), item.get("authority"), item.get("document_id"),
        item.get("new_document_version")
    ) == identity), None)
    if existing:
        return result, existing["link_id"], False
    now = _now()
    identifier = link_id or f"TRACE-{uuid.uuid4().hex[:12].upper()}"
    link = {
        "link_id": identifier, "change_id": change_id,
        "project_id": str(project_id).strip(), "product": str(product).strip(),
        "application": str(application).strip(), "authority": str(authority).strip(),
        "document_id": str(document_id).strip(), "document_path": str(document_path).strip(),
        "old_document_version": str(old_document_version).strip(),
        "new_document_version": str(new_document_version).strip(),
        "sequence": str(sequence).strip(), "lifecycle_operation": str(lifecycle_operation).strip(),
        "impact_review_ids": sorted(set(impact_review_ids or [])),
        "decision": decision, "decision_reviewer": str(decision_reviewer).strip(),
        "decision_rationale": str(decision_rationale).strip(),
        "implementation_status": implementation_status, "owner": str(owner).strip(),
        "target_date": str(target_date).strip(), "created_at": now, "updated_at": now,
    }
    result["links"].append(link)
    result["audit_events"].append({
        "event_id": uuid.uuid4().hex, "occurred_at": now,
        "event_type": "change_linked_to_submission", "change_id": change_id,
        "link_id": identifier, "actor": str(decision_reviewer).strip() or "System",
        "details": {"project_id": project_id, "application": application,
                    "document_id": document_id, "decision": decision},
    })
    return result, identifier, True


def update_traceability_decision(registry, link_id, *, decision, reviewer, rationale,
                                 effective_date_verified=None):
    if decision not in DECISIONS:
        raise ValueError("Unsupported applicability decision.")
    if decision in {"Applicable", "Not Applicable"} and (
        not reviewer.strip() or not rationale.strip()
    ):
        raise ValueError("Reviewer and rationale are required for a final applicability decision.")
    result = deepcopy(registry)
    link = next((item for item in result["links"] if item["link_id"] == link_id), None)
    if link is None:
        raise KeyError(f"Unknown traceability link: {link_id}")
    old = link["decision"]
    link["decision"] = decision
    link["decision_reviewer"] = reviewer.strip()
    link["decision_rationale"] = rationale.strip()
    link["updated_at"] = _now()
    if effective_date_verified is not None:
        change = next(item for item in result["changes"] if item["change_id"] == link["change_id"])
        change["effective_date_verified"] = bool(effective_date_verified)
    result["audit_events"].append({
        "event_id": uuid.uuid4().hex, "occurred_at": link["updated_at"],
        "event_type": "traceability_decision_updated", "change_id": link["change_id"],
        "link_id": link_id, "actor": reviewer.strip(),
        "details": {"previous": old, "new": decision, "rationale": rationale.strip(),
                    "effective_date_verified": effective_date_verified},
    })
    return result


def record_implementation_evidence(registry, link_id, *, evidence_type, reference,
                                   description, recorded_by, outcome="Recorded",
                                   file_path="", recorded_at=None):
    if outcome not in {"Recorded", "Pass", "Fail", "Verified"}:
        raise ValueError("Unsupported evidence outcome.")
    if not all(str(value).strip() for value in (evidence_type, reference, description, recorded_by)):
        raise ValueError("Evidence type, reference, description and recorder are required.")
    result = deepcopy(registry)
    link = next((item for item in result["links"] if item["link_id"] == link_id), None)
    if link is None:
        raise KeyError(f"Unknown traceability link: {link_id}")
    path = Path(file_path).expanduser() if file_path else None
    digest = None
    if path:
        if not path.is_file():
            raise FileNotFoundError(f"Evidence file does not exist: {path}")
        digest = sha256(path.read_bytes()).hexdigest()
    now = recorded_at or _now()
    item = {
        "evidence_id": f"EVID-{uuid.uuid4().hex[:12].upper()}",
        "link_id": link_id, "change_id": link["change_id"],
        "evidence_type": evidence_type.strip(), "reference": reference.strip(),
        "description": description.strip(), "recorded_by": recorded_by.strip(),
        "outcome": outcome, "file_path": str(path.resolve()) if path else "",
        "sha256": digest, "recorded_at": now,
    }
    result["implementation_evidence"].append(item)
    result["audit_events"].append({
        "event_id": uuid.uuid4().hex, "occurred_at": now,
        "event_type": "implementation_evidence_recorded", "change_id": link["change_id"],
        "link_id": link_id, "actor": recorded_by.strip(),
        "details": {"evidence_id": item["evidence_id"], "outcome": outcome,
                    "sha256": digest},
    })
    return result, item


def update_implementation_status(registry, link_id, *, status, owner="", target_date="",
                                 reviewer="", rationale=""):
    if status not in IMPLEMENTATION_STATES:
        raise ValueError("Unsupported implementation status.")
    if status == "Verified" and (not reviewer.strip() or not rationale.strip()):
        raise ValueError("Reviewer and verification rationale are required for Verified status.")
    result = deepcopy(registry)
    link = next((item for item in result["links"] if item["link_id"] == link_id), None)
    if link is None:
        raise KeyError(f"Unknown traceability link: {link_id}")
    if status == "Verified" and not any(
        item.get("link_id") == link_id and item.get("outcome") in {"Pass", "Verified"}
        for item in result["implementation_evidence"]
    ):
        raise ValueError("Verified status requires recorded passing implementation evidence.")
    previous = link["implementation_status"]
    link.update({"implementation_status": status, "owner": owner.strip() or link.get("owner", ""),
                 "target_date": target_date.strip() or link.get("target_date", ""),
                 "updated_at": _now()})
    result["audit_events"].append({
        "event_id": uuid.uuid4().hex, "occurred_at": link["updated_at"],
        "event_type": "implementation_status_updated", "change_id": link["change_id"],
        "link_id": link_id, "actor": reviewer.strip() or "System",
        "details": {"previous": previous, "new": status, "rationale": rationale.strip()},
    })
    return result


def build_traceability_matrix(registry):
    """Flatten source change -> application -> document -> review -> evidence links."""
    validate_traceability_registry(registry)
    changes = {item["change_id"]: item for item in registry["changes"]}
    evidence_by_link = {}
    for item in registry["implementation_evidence"]:
        evidence_by_link.setdefault(item["link_id"], []).append(item)
    rows = []
    for link in registry["links"]:
        change = changes[link["change_id"]]
        evidence = evidence_by_link.get(link["link_id"], [])
        rows.append({
            "link_id": link["link_id"],
            "change_id": change["change_id"], "source_title": change["source_title"],
            "authority": link["authority"], "source_version": change.get("old_version", ""),
            "target_version": change.get("new_version", ""),
            "effective_date_candidate": change.get("effective_date_candidate", ""),
            "effective_date_verified": change.get("effective_date_verified", False),
            "project_id": link["project_id"], "product": link["product"],
            "application": link["application"], "document_id": link["document_id"],
            "document_path": link["document_path"], "old_document_version": link["old_document_version"],
            "new_document_version": link["new_document_version"], "sequence": link["sequence"],
            "lifecycle_operation": link["lifecycle_operation"],
            "decision": link["decision"], "decision_reviewer": link["decision_reviewer"],
            "decision_rationale": link["decision_rationale"],
            "impact_review_ids": list(link["impact_review_ids"]),
            "implementation_status": link["implementation_status"], "owner": link["owner"],
            "target_date": link["target_date"], "evidence_count": len(evidence),
            "evidence_outcomes": [item["outcome"] for item in evidence],
            "evidence_ids": [item["evidence_id"] for item in evidence],
        })
    return {
        "change_count": len(changes), "submission_link_count": len(rows),
        "linked_applications": len({(row["project_id"], row["application"], row["authority"]) for row in rows}),
        "implementation_evidence_count": len(registry["implementation_evidence"]),
        "rows": sorted(rows, key=lambda row: (row["change_id"], row["project_id"], row["application"], row["document_id"])),
        "audit_event_count": len(registry["audit_events"]),
        "limitations": [
            "Links are explicitly recorded by users and do not prove legal applicability.",
            "Candidate effective dates remain unverified until a reviewer confirms them against the controlling source.",
            "Document version fields are user-entered references, not cryptographic proof of the deployed document unless backed by evidence.",
            "Evidence file paths and SHA-256 values are references and fingerprints; files are not copied into this registry.",
            "Verified is a reviewer-managed implementation state, not regulator approval or proof of submission acceptance.",
            "This registry is local JSON storage, not a multi-user concurrent collaboration system.",
        ],
    }


def filter_traceability_rows(matrix, *, authority=None, project_id=None, application=None,
                             decision=None, implementation_status=None):
    rows = matrix.get("rows", [])
    filters = {
        "authority": authority, "project_id": project_id, "application": application,
        "decision": decision, "implementation_status": implementation_status,
    }
    return [row for row in rows if all(
        not value or value == "All" or row.get(key) == value
        for key, value in filters.items()
    )]


def render_traceability_html(matrix, rows=None):
    from html import escape
    selected = rows if rows is not None else matrix.get("rows", [])
    headers = ("Change", "Source", "Authority", "Project", "Product", "Application",
               "Document", "Old version", "New version", "Decision", "Implementation",
               "Owner", "Evidence")
    columns = ("change_id", "source_title", "authority", "project_id", "product",
               "application", "document_id", "old_document_version",
               "new_document_version", "decision", "implementation_status", "owner",
               "evidence_count")
    table_rows = []
    for row in selected:
        cells = "".join(f"<td>{escape(str(row.get(key, '') or ''))}</td>" for key in columns)
        table_rows.append(f"<tr>{cells}</tr>")
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>Regulatory Change Traceability</title>"
        "<style>body{font:14px system-ui,sans-serif;margin:2rem}table{border-collapse:collapse;width:100%}"
        "th,td{border:1px solid #ccd2da;padding:.5rem;text-align:left}th{background:#eef1f5}</style>"
        "<h1>Regulatory Change-to-Submission Traceability</h1>"
        f"<p>Regulatory changes: {matrix.get('change_count',0)} · Submission links: {len(selected)}"
        f" · Evidence records: {matrix.get('implementation_evidence_count',0)}</p>"
        "<table><thead><tr>" + "".join(f"<th>{escape(item)}</th>" for item in headers)
        + "</tr></thead><tbody>" + "".join(table_rows) + "</tbody></table>"
        "<h2>Interpretation limits</h2><ul>"
        + "".join(f"<li>{escape(item)}</li>" for item in matrix.get("limitations", []))
        + "</ul></html>"
    )


def write_traceability_html(matrix, destination, rows=None):
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_traceability_html(matrix, rows), encoding="utf-8")
    return path
