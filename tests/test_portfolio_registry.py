import json

from open_ectd_validator.portfolio_registry import (
    add_snapshot, load_registry, materialize_projects, register_project, save_registry,
)


def test_registry_persists_project_and_multiple_snapshots(tmp_path):
    registry_path = tmp_path / "portfolio" / "registry.json"
    registry = load_registry(registry_path)
    register_project(registry, project_id="PRJ-001", product="Drug A",
                     application="NDA 123", authority="FDA")
    first = tmp_path / "run-1.json"
    second = tmp_path / "run-2.json"
    first.write_text(json.dumps({"generated_at": "2026-12-01T00:00:00Z",
                                 "findings": [{"finding_id": "f1"}]}), encoding="utf-8")
    second.write_text(json.dumps({"generated_at": "2026-12-02T00:00:00Z",
                                  "findings": [{"finding_id": "f2"}]}), encoding="utf-8")

    _, added_first = add_snapshot(registry, "PRJ-001", first, registry_path=registry_path)
    _, added_second = add_snapshot(registry, "PRJ-001", second, registry_path=registry_path)
    _, duplicate_added = add_snapshot(registry, "PRJ-001", second, registry_path=registry_path)
    assert added_first and added_second and not duplicate_added
    save_registry(registry, registry_path)

    loaded = load_registry(registry_path)
    projects = materialize_projects(loaded)
    assert len(projects) == 1
    assert len(projects[0]["reports"]) == 2
    assert projects[0]["metadata"]["authority"] == "FDA"
    assert [r["generated_at"] for r in projects[0]["reports"]] == [
        "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z"
    ]


def test_registry_rejects_duplicate_project_ids_by_updating_metadata():
    registry = {"schema_version": 1, "projects": []}
    first = register_project(registry, project_id="PRJ-1", product="Drug",
                             application="NDA", authority="FDA")
    second = register_project(registry, project_id="PRJ-1", product="Drug",
                              application="NDA", authority="EMA")
    assert first is second
    assert len(registry["projects"]) == 1
    assert second["metadata"]["authority"] == "EMA"


def test_registry_invalid_schema_is_rejected(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"schema_version": 99, "projects": []}', encoding="utf-8")
    try:
        load_registry(path)
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Expected invalid registry schema to fail")


def test_registry_materializes_remediation_plans_from_sidecar(tmp_path):
    registry_path = tmp_path / "portfolio" / "registry.json"
    registry = load_registry(registry_path)
    register_project(registry, project_id="PRJ-REMED", product="Drug",
                     application="NDA", authority="FDA")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"generated_at": "2026-12-10T00:00:00Z",
                                  "findings": [{"finding_id": "f1"}]}), encoding="utf-8")
    sidecar = tmp_path / "review.json"
    sidecar.write_text(json.dumps({
        "resolutions": {}, "audit_events": [],
        "remediation_plans": {"f1": {"finding_id": "f1", "status": "Verified"}},
    }), encoding="utf-8")
    add_snapshot(registry, "PRJ-REMED", report, registry_path=registry_path,
                 resolution_path=sidecar)
    projects = materialize_projects(registry)
    assert projects[0]["resolutions"]["remediation_plans"]["f1"]["status"] == "Verified"
