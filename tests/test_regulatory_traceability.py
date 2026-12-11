from open_ectd_validator.regulatory_traceability import (
    build_traceability_matrix, filter_traceability_rows, link_change_to_submission,
    new_traceability_registry, record_implementation_evidence,
    register_regulatory_change, render_traceability_html, save_traceability_registry,
    load_traceability_registry, update_implementation_status,
    update_traceability_decision,
)


def _comparison():
    return {
        "comparison_id": "SPEC-COMP-1",
        "old_document": {"sha256": "oldhash", "filename": "guide-v1.pdf"},
        "new_document": {"sha256": "newhash", "filename": "guide-v2.pdf"},
        "summary": {"changed_sections": 2, "added_hunks": 1},
        "candidate_identifiers": {"new": {"candidate_criterion_ids": ["FDA-CRIT-1306"]}},
        "knowledge_base_traceability": [{"criterion_id": "FDA-CRIT-1306"}],
        "semantic_classification": {"classifications": []},
    }


def _registered():
    registry, change_id, created = register_regulatory_change(
        new_traceability_registry(), _comparison(), authority="FDA",
        source_title="FDA Validation Criteria", old_version="4.6",
        new_version="4.7", effective_date="2026-10-16",
    )
    assert created
    return registry, change_id


def test_register_change_is_idempotent_and_preserves_source_fingerprints():
    registry, change_id = _registered()
    same, duplicate_id, created = register_regulatory_change(
        registry, _comparison(), authority="FDA",
        source_title="FDA Validation Criteria", old_version="4.6", new_version="4.7",
    )
    assert not created
    assert duplicate_id == change_id
    assert same["changes"][0]["old_document"]["sha256"] == "oldhash"


def test_link_change_to_multiple_applications_and_document_versions():
    registry, change_id = _registered()
    for app, doc in [("NDA 100", "doc-1"), ("BLA 200", "doc-2")]:
        registry, _, created = link_change_to_submission(
            registry, change_id, project_id="P1", product="Drug A",
            application=app, authority="FDA", document_id=doc,
            old_document_version="v1", new_document_version="v2",
        )
        assert created
    matrix = build_traceability_matrix(registry)
    assert matrix["linked_applications"] == 2
    assert matrix["submission_link_count"] == 2


def test_decision_requires_reviewer_and_rationale():
    registry, change_id = _registered()
    registry, link_id, _ = link_change_to_submission(
        registry, change_id, project_id="P1", product="Drug A",
        application="NDA 100", authority="FDA",
    )
    import pytest
    with pytest.raises(ValueError):
        update_traceability_decision(
            registry, link_id, decision="Applicable", reviewer="", rationale=""
        )
    updated = update_traceability_decision(
        registry, link_id, decision="Applicable", reviewer="Reviewer A",
        rationale="Confirmed against current FDA source.", effective_date_verified=True,
    )
    assert updated["links"][0]["decision"] == "Applicable"
    assert updated["changes"][0]["effective_date_verified"] is True


def test_verified_implementation_requires_passing_evidence(tmp_path):
    import pytest
    registry, change_id = _registered()
    registry, link_id, _ = link_change_to_submission(
        registry, change_id, project_id="P1", product="Drug A",
        application="NDA 100", authority="FDA",
    )
    with pytest.raises(ValueError):
        update_implementation_status(
            registry, link_id, status="Verified", reviewer="Reviewer A",
            rationale="Verified.",
        )
    evidence_file = tmp_path / "test-report.json"
    evidence_file.write_text('{"result":"passed"}', encoding="utf-8")
    registry, evidence = record_implementation_evidence(
        registry, link_id, evidence_type="Regression report",
        reference="CI run 123", description="Regression suite passed",
        recorded_by="Reviewer A", outcome="Pass", file_path=str(evidence_file),
    )
    assert evidence["sha256"]
    registry = update_implementation_status(
        registry, link_id, status="Verified", reviewer="Reviewer A",
        rationale="Evidence reviewed and accepted.",
    )
    assert registry["links"][0]["implementation_status"] == "Verified"


def test_registry_round_trip_and_html_escaping(tmp_path):
    registry, change_id = _registered()
    registry, _, _ = link_change_to_submission(
        registry, change_id, project_id="P1", product="<script>",
        application="NDA 100", authority="FDA",
    )
    path = tmp_path / "traceability.json"
    save_traceability_registry(registry, path)
    loaded = load_traceability_registry(path)
    matrix = build_traceability_matrix(loaded)
    rows = filter_traceability_rows(matrix, authority="FDA", project_id="P1")
    html = render_traceability_html(matrix, rows)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert matrix["audit_event_count"] == 2
