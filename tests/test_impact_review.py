import hashlib

import pytest

from open_ectd_validator.impact_review import (
    add_impact_evidence, import_impact_assessment, load_impact_reviews,
    save_impact_reviews, summarize_impact_reviews, update_impact_review,
    get_impact_review_audit,
)


def _assessment():
    return {
        "assessment_id": "assessment-1",
        "comparison_id": "comparison-1",
        "lifecycle_link": {"sequence": "0002", "operation": "replace"},
        "candidate_impacts": [
            {"module_id": "M3", "candidate_sections": ["3.2.S.1.2"],
             "mapping_basis": ["document_path"]},
            {"module_id": "M5", "candidate_sections": ["5.3"],
             "mapping_basis": ["explicit_section_reference_in_path_or_changed_text"]},
        ],
        "correlated_findings": [{"rule_id": "FDA-CRIT-1"}],
        "change_evidence": [{"kind": "text", "change_type": "modified"}],
    }


def test_import_creates_one_review_per_candidate_and_is_idempotent(tmp_path):
    store = {"store_version": "1.0", "reviews": [], "audit_events": []}
    store, created = import_impact_assessment(
        store, _assessment(), project_id="P-100", product="Drug A",
        application="NDA 123", authority="FDA", owner="Reviewer A",
    )
    assert len(created) == 2
    assert len(store["reviews"]) == 2
    assert all(item["status"] == "Pending" for item in store["reviews"])
    repeated, duplicate_ids = import_impact_assessment(
        store, _assessment(), project_id="P-100", product="Drug A",
    )
    assert duplicate_ids == []
    assert len(repeated["reviews"]) == 2


def test_confirm_reject_require_reviewer_and_rationale():
    store, ids = import_impact_assessment(
        {"store_version": "1.0", "reviews": [], "audit_events": []},
        _assessment(), project_id="P-1",
    )
    with pytest.raises(ValueError, match="reviewer is required"):
        update_impact_review(store, ids[0], status="Confirmed")
    with pytest.raises(ValueError, match="rationale is required"):
        update_impact_review(store, ids[0], status="Rejected", reviewer="QA")
    changed = update_impact_review(
        store, ids[0], status="Confirmed", reviewer="QA",
        rationale="Reviewed against the applicable approved specification.",
        owner="Regulatory Publishing",
    )
    item = next(value for value in changed["reviews"] if value["review_id"] == ids[0])
    assert item["status"] == "Confirmed"
    assert len(get_impact_review_audit(changed, ids[0])) == 2


def test_evidence_records_note_and_file_hash(tmp_path):
    attachment = tmp_path / "support.txt"
    attachment.write_text("review evidence", encoding="utf-8")
    store, ids = import_impact_assessment(
        {"store_version": "1.0", "reviews": [], "audit_events": []},
        _assessment(), project_id="P-1",
    )
    changed = add_impact_evidence(
        store, ids[0], title="Specification excerpt", note="Section reviewed.",
        file_path=attachment, added_by="QA",
    )
    evidence = changed["reviews"][0]["evidence"][0]
    assert evidence["sha256"] == hashlib.sha256(b"review evidence").hexdigest()
    assert evidence["file_size"] == attachment.stat().st_size
    assert len(get_impact_review_audit(changed, ids[0])) == 2


def test_portfolio_summary_tracks_applications_and_statuses():
    store, _ = import_impact_assessment(
        {"store_version": "1.0", "reviews": [], "audit_events": []},
        _assessment(), project_id="P-1", product="Drug A",
        application="NDA 1", authority="FDA",
    )
    summary = summarize_impact_reviews(store)
    assert summary["total"] == 2
    assert summary["applications"][0]["application"] == "NDA 1"
    assert summary["by_status"]["Pending"] == 2
    second_app, created = import_impact_assessment(
        store, _assessment(), project_id="P-1", product="Drug A",
        application="BLA 2", authority="FDA",
    )
    assert len(created) == 2
    assert len(summarize_impact_reviews(second_app)["applications"]) == 2


def test_registry_round_trip(tmp_path):
    path = tmp_path / "registry.json"
    store, _ = import_impact_assessment(
        {"store_version": "1.0", "reviews": [], "audit_events": []},
        _assessment(), project_id="P-1",
    )
    save_impact_reviews(store, path)
    assert len(load_impact_reviews(path)["reviews"]) == 2
