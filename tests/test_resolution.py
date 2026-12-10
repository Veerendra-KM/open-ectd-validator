from datetime import datetime, timezone

import pytest

from open_ectd_validator.resolution import (
    attach_resolutions,
    compare_reports,
    default_store_path,
    load_resolutions,
    save_resolutions,
    update_resolution,
)


def test_default_sidecar_is_outside_submission(tmp_path):
    root = tmp_path / "submission"
    root.mkdir()
    assert default_store_path(root).parent == tmp_path / ".open-ectd-validator"


def test_reviewer_decision_round_trip_is_separate(tmp_path):
    root = tmp_path / "submission"
    root.mkdir()
    path = default_store_path(root)
    stamp = datetime(2026, 12, 10, tzinfo=timezone.utc)
    store = update_resolution(
        load_resolutions(path), "abc123", status="In Review",
        reviewer="Reviewer A", comment="Checking source document.",
        updated_at=stamp,
    )
    save_resolutions(store, path)
    loaded = load_resolutions(path)
    assert loaded["resolutions"]["abc123"]["status"] == "In Review"
    assert loaded["resolutions"]["abc123"]["reviewer"] == "Reviewer A"
    assert not (root / ".open-ectd-validator").exists()


def test_status_validation():
    with pytest.raises(ValueError):
        update_resolution({"resolutions": {}}, "abc", status="Closed")


def test_update_preserves_previous_notes():
    original = update_resolution({"resolutions": {}}, "abc", status="In Review", comment="Investigating")
    revised = update_resolution(original, "abc", status="Resolved", resolution_note="Corrected source file")
    assert revised["resolutions"]["abc"]["comment"] == "Investigating"
    assert revised["resolutions"]["abc"]["resolution_note"] == "Corrected source file"


def test_attach_does_not_mutate_original_findings():
    original = [{"finding_id": "abc", "message": "raw validator result"}]
    store = update_resolution({"resolutions": {}}, "abc", status="Accepted")
    enriched = attach_resolutions(original, store)
    assert "review" not in original[0]
    assert enriched[0]["review"]["status"] == "Accepted"


def test_compare_reports_tracks_new_persistent_and_absent_findings():
    before = {"generated_at": "before", "findings": [
        {"finding_id": "a", "rule_id": "R1", "path": "0001/m1/a.xml"},
        {"finding_id": "b", "rule_id": "R2", "path": "0001/m2/b.xml"},
    ]}
    after = {"generated_at": "after", "findings": [
        {"finding_id": "b", "rule_id": "R2", "path": "0001/m2/b.xml"},
        {"finding_id": "c", "rule_id": "R3", "path": "0002/m3/c.xml"},
    ]}
    diff = compare_reports(before, after)
    assert [item["finding_id"] for item in diff["resolved_or_not_reproduced"]] == ["a"]
    assert [item["finding_id"] for item in diff["persistent_findings"]] == ["b"]
    assert [item["finding_id"] for item in diff["new_findings"]] == ["c"]
