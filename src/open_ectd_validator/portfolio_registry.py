"""Persistent local registry for grouping validation snapshots by regulatory project."""

import hashlib
import json
from pathlib import Path
from uuid import uuid4

REGISTRY_VERSION = 1


def default_registry_path():
    """Return the user-level registry path, outside all submission packages."""
    return Path.home() / ".open-ectd-validator" / "portfolio" / "registry.json"


def load_registry(path=None):
    target = Path(path or default_registry_path())
    if not target.exists():
        return {"schema_version": REGISTRY_VERSION, "projects": []}
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != REGISTRY_VERSION:
        raise ValueError("Unsupported or invalid portfolio registry schema.")
    if not isinstance(data.get("projects"), list):
        raise ValueError("Portfolio registry projects must be a list.")
    return data


def save_registry(registry, path=None):
    target = Path(path or default_registry_path())
    if registry.get("schema_version") != REGISTRY_VERSION:
        raise ValueError("Unsupported portfolio registry schema.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(target)
    return target


def register_project(registry, *, project_id, product, application, authority):
    project_id = str(project_id).strip()
    if not project_id:
        raise ValueError("Project ID cannot be empty.")
    existing = next((item for item in registry["projects"] if item["metadata"]["project_id"] == project_id), None)
    metadata = {
        "project_id": project_id,
        "project": project_id,
        "product": str(product).strip() or "Unspecified",
        "application": str(application).strip() or "Unspecified",
        "authority": str(authority).strip() or "Unspecified",
    }
    if existing:
        existing["metadata"] = metadata
        return existing
    project = {"project_key": uuid4().hex, "metadata": metadata, "snapshots": []}
    registry["projects"].append(project)
    return project


def add_snapshot(registry, project_id, report_path, *, registry_path=None, resolution_path=None):
    """Copy a report snapshot into the registry, deduplicating identical report bytes."""
    source = Path(report_path)
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    project = next(
        (item for item in registry["projects"] if item["metadata"]["project_id"] == project_id),
        None,
    )
    if project is None:
        raise KeyError(f"Unknown portfolio project: {project_id}")
    existing = next((item for item in project["snapshots"] if item["sha256"] == digest), None)
    if existing:
        return existing, False
    registry_file = Path(registry_path or default_registry_path())
    snapshot_dir = registry_file.parent / "snapshots" / project["project_key"]
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    destination = snapshot_dir / f"{digest[:16]}.json"
    if not destination.exists():
        destination.write_bytes(raw)
    snapshot = {
        "snapshot_id": uuid4().hex,
        "report_path": str(destination),
        "source_name": source.name,
        "sha256": digest,
        "generated_at": "",
        "resolution_path": str(resolution_path) if resolution_path else None,
    }
    try:
        report = json.loads(raw.decode("utf-8"))
        snapshot["generated_at"] = str(report.get("generated_at") or "")
    except (UnicodeDecodeError, json.JSONDecodeError):
        destination.unlink(missing_ok=True)
        raise ValueError("Selected report is not valid UTF-8 JSON.")
    project["snapshots"].append(snapshot)
    project["snapshots"].sort(key=lambda item: item.get("generated_at") or "")
    return snapshot, True


def materialize_projects(registry):
    """Load registered report snapshots and optional reviewer sidecars for analytics."""
    projects = []
    for entry in registry["projects"]:
        reports = []
        resolutions = {"resolutions": {}, "audit_events": [], "remediation_plans": {}}
        for snapshot in entry.get("snapshots", []):
            try:
                report = json.loads(Path(snapshot["report_path"]).read_text(encoding="utf-8"))
                if isinstance(report, dict) and isinstance(report.get("findings"), list):
                    report["_portfolio_snapshot_path"] = str(snapshot.get("report_path") or "")
                    report["_portfolio_snapshot_id"] = snapshot.get("snapshot_id")
                    reports.append(report)
            except (OSError, ValueError, KeyError):
                continue
        sidecars = [item.get("resolution_path") for item in entry.get("snapshots", []) if item.get("resolution_path")]
        for sidecar in sidecars:
            try:
                data = json.loads(Path(sidecar).read_text(encoding="utf-8"))
                resolutions["resolutions"].update(data.get("resolutions", {}))
                resolutions["audit_events"].extend(data.get("audit_events", []))
                resolutions["remediation_plans"].update(data.get("remediation_plans", {}))
            except (OSError, ValueError, KeyError):
                continue
        unique_events = {}
        for event in resolutions["audit_events"]:
            event_key = event.get("event_id") or (
                event.get("finding_id"), event.get("occurred_at"), event.get("changes")
            )
            unique_events[event_key] = event
        resolutions["audit_events"] = list(unique_events.values())
        projects.append({"metadata": dict(entry["metadata"]), "reports": reports, "resolutions": resolutions})
    return projects
