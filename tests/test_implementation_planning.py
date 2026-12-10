import pytest

from open_ectd_validator.implementation_planning import (
    approve_task,
    assign_task,
    build_implementation_plan,
    record_regression_check,
    set_plan_status,
    update_task_status,
)


def _inputs():
    comparison = {
        "comparison_id": "CMP-001",
        "semantic_classification": {
            "classifications": [{
                "hunk_index": 0,
                "candidate_rule_ids": ["FDA-CRIT-0002", "FDA-CRIT-9999"],
                "classifications": [{
                    "category": "modified_validation_criterion",
                    "evidence": ["previous: High", "current: Critical"],
                }],
            }, {
                "hunk_index": 1,
                "candidate_rule_ids": [],
                "classifications": [{
                    "category": "effective_date_change",
                    "evidence": ["current: Effective date: 2027-01-01"],
                }],
            }, {
                "hunk_index": 2,
                "candidate_rule_ids": [],
                "classifications": [{
                    "category": "unclassified_text_change",
                    "evidence": [],
                }],
            }],
        },
    }
    impact = {
        "source_id": "FDA_VALIDATION_4_7",
        "source_title": "FDA validation criteria",
        "candidate_rule_impacts": [{
            "rule_id": "FDA-CRIT-0002",
            "profile_id": "FDA-ECTD-3.2.2",
            "authority": "FDA",
            "source_ids": ["FDA_VALIDATION_4_7"],
        }],
    }
    return comparison, impact


def test_build_plan_intersects_candidate_rules_and_source_impact():
    comparison, impact = _inputs()
    plan = build_implementation_plan(comparison, impact, plan_id="PLAN-1",
                                     created_at="2026-12-10T00:00:00+00:00")
    assert plan["plan_id"] == "PLAN-1"
    assert len(plan["tasks"]) == 3
    rule_task = next(item for item in plan["tasks"]
                     if item["category"] == "modified_validation_criterion")
    assert rule_task["candidate_rule_id"] == "FDA-CRIT-0002"
    assert rule_task["candidate_profiles"] == ["FDA-ECTD-3.2.2"]
    assert rule_task["source_ids"] == ["FDA_VALIDATION_4_7"]
    unmatched = next(item for item in plan["tasks"]
                    if item.get("candidate_rule_id") == "FDA-CRIT-9999")
    assert unmatched["candidate_profiles"] == []
    assert unmatched["source_ids"] == []
    assert plan["activation"]["activated"] is False


def test_unclassified_hunks_do_not_create_implementation_tasks():
    comparison, impact = _inputs()
    comparison["semantic_classification"]["classifications"] = [
        comparison["semantic_classification"]["classifications"][-1]
    ]
    assert build_implementation_plan(comparison, impact)["tasks"] == []


def test_task_requires_assignment_and_passing_regression_before_approval():
    comparison, impact = _inputs()
    plan = build_implementation_plan(comparison, impact)
    task = plan["tasks"][0]
    with pytest.raises(ValueError, match="owner and target date"):
        update_task_status(plan, task["task_id"], "In Progress", "Reviewer")
    with pytest.raises(ValueError, match="passing regression"):
        approve_task(plan, task["task_id"], "Approver", "Reviewed")

    assign_task(plan, task["task_id"], "Rule owner", "2027-01-15", "Coordinator")
    update_task_status(plan, task["task_id"], "In Progress", "Rule owner")
    record_regression_check(
        plan, task["task_id"], suite="FDA rule regression",
        outcome="Pass", run_reference="CI-123", recorded_by="Rule owner",
    )
    approved = approve_task(plan, task["task_id"], "Independent reviewer", "Evidence reviewed")
    assert approved["status"] == "Approved"
    assert approved["approval"]["based_on_check_id"]
    assert plan["activation"]["activated"] is False


def test_failed_regression_blocks_approval_until_later_pass():
    comparison, impact = _inputs()
    plan = build_implementation_plan(comparison, impact)
    task = plan["tasks"][0]
    assign_task(plan, task["task_id"], "Owner", "2027-02-01", "Coordinator")
    record_regression_check(
        plan, task["task_id"], suite="Regression", outcome="Fail",
        run_reference="CI-FAIL", recorded_by="Owner",
    )
    with pytest.raises(ValueError, match="latest passing"):
        approve_task(plan, task["task_id"], "Reviewer", "Not ready")
    record_regression_check(
        plan, task["task_id"], suite="Regression", outcome="Pass",
        run_reference="CI-PASS", recorded_by="Owner",
    )
    approve_task(plan, task["task_id"], "Reviewer", "Now passed")
    assert task["status"] == "Approved"


def test_plan_approval_requires_every_task_approved():
    comparison, impact = _inputs()
    plan = build_implementation_plan(comparison, impact)
    with pytest.raises(ValueError, match="Every task"):
        set_plan_status(plan, "Approved", "Reviewer", "Approve plan")
    assert plan["status"] == "Draft"


def test_invalid_dates_and_missing_regression_metadata_are_rejected():
    comparison, impact = _inputs()
    plan = build_implementation_plan(comparison, impact)
    task = plan["tasks"][0]
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        assign_task(plan, task["task_id"], "Owner", "15-01-2027", "Coordinator")
    assign_task(plan, task["task_id"], "Owner", "2027-01-15", "Coordinator")
    with pytest.raises(ValueError, match="run reference"):
        record_regression_check(
            plan, task["task_id"], suite="Regression", outcome="Pass",
            run_reference="", recorded_by="Owner",
        )
