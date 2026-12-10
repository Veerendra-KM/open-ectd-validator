from datetime import datetime, timezone
import pytest
from open_ectd_validator.remediation import (
    add_remediation_evidence, approve_remediation_plan, create_remediation_plan,
    record_verification, update_remediation_plan,
)

def _plan():
    finding = {
        "finding_id": "finding-1", "rule_id": "FDA-CRIT-1306",
        "recommendation": "Review leaf references.",
        "regulatory_context": {"authority": "FDA", "criterion_id": "1306"},
        "rule_relationship": {"remediation": "Compare content inventory to leaf references."},
    }
    return create_remediation_plan(
        {"resolutions": {}}, finding, owner="Publishing",
        verification_steps=["Re-run file inventory check", "Review updated index.xml"],
        created_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
    )

def test_create_plan_preserves_finding_and_captures_traceability():
    finding = {"finding_id": "finding-1", "rule_id": "FDA-CRIT-1306",
               "recommendation": "Review", "regulatory_context": {"criterion_id": "1306"}}
    original = dict(finding)
    store = create_remediation_plan({"resolutions": {}}, finding, action="Correct leaf reference")
    assert finding == original
    plan = store["remediation_plans"]["finding-1"]
    assert plan["status"] == "Draft"
    assert plan["criterion_id"] == "1306"
    assert plan["action"] == "Correct leaf reference"
    assert store["audit_events"][-1]["event_type"] == "remediation_plan_created"

def test_evidence_and_verification_required_before_approval():
    store = _plan()
    with pytest.raises(ValueError, match="verification"):
        approve_remediation_plan(store, "finding-1", reviewer="QA", note="Approved")
    steps = list(store["remediation_plans"]["finding-1"]["verification_steps"])
    for step in steps:
        store = record_verification(
            store, "finding-1", step["step_id"], status="Pass",
            result_note="Check completed and evidence retained.", verified_by="QA",
        )
    with pytest.raises(ValueError, match="evidence"):
        approve_remediation_plan(store, "finding-1", reviewer="QA", note="Evidence missing")
    store = add_remediation_evidence(
        store, "finding-1", description="Updated index.xml reviewed",
        evidence_type="Document review", reference="review-record-42", added_by="Publisher",
    )
    for step in steps:
        store = record_verification(
            store, "finding-1", step["step_id"], status="Pass",
            result_note="Check completed and evidence retained.", verified_by="QA",
        )
    store = approve_remediation_plan(store, "finding-1", reviewer="QA Lead",
                                     note="Evidence and checks reviewed.")
    approval = store["remediation_plans"]["finding-1"]["approval"]
    assert approval["approved"] is True
    assert store["remediation_plans"]["finding-1"]["status"] == "Verified"
    assert any(event["event_type"] == "remediation_plan_approved"
               for event in store["audit_events"])

def test_failed_verification_blocks_approval_and_invalid_status_rejected():
    store = _plan()
    step = store["remediation_plans"]["finding-1"]["verification_steps"][0]
    store = record_verification(store, "finding-1", step["step_id"], status="Fail",
                                result_note="Finding remains.", verified_by="QA")
    with pytest.raises(ValueError, match="verification"):
        approve_remediation_plan(store, "finding-1", reviewer="QA", note="Try approve")
    with pytest.raises(ValueError):
        update_remediation_plan(store, "finding-1", status="Closed")

def test_plan_status_update_and_audit_event():
    store = update_remediation_plan(_plan(), "finding-1", status="In Progress", owner="Reviewer B")
    plan = store["remediation_plans"]["finding-1"]
    assert plan["status"] == "In Progress"
    assert plan["owner"] == "Reviewer B"
    assert store["audit_events"][-1]["event_type"] == "remediation_plan_updated"

def test_verified_status_cannot_be_set_manually_and_failed_recheck_revokes_it():
    store = _plan()
    with pytest.raises(ValueError, match="only after"):
        update_remediation_plan(store, "finding-1", status="Verified")
    steps = list(store["remediation_plans"]["finding-1"]["verification_steps"])
    for step in steps:
        store = record_verification(
            store, "finding-1", step["step_id"], status="Pass",
            result_note="Passed.", verified_by="QA",
        )
    assert store["remediation_plans"]["finding-1"]["status"] == "Verified"
    store = record_verification(
        store, "finding-1", steps[0]["step_id"], status="Fail",
        result_note="Regression detected.", verified_by="QA",
    )
    assert store["remediation_plans"]["finding-1"]["status"] == "Implemented"
