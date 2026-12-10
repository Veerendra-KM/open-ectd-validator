import json
import pytest
import yaml

from open_ectd_validator.rule_studio import (
    compare_rule_draft, create_rule_draft, decide_rule_review,
    default_regression_spec, empty_studio, export_approved_profile_patch,
    fork_rule_draft, load_studio, parse_rule_yaml, record_studio_regression,
    save_studio, submit_rule_for_review, update_rule_draft, validate_rule_draft,
)


def _draft():
    return {
        "profile_path": "fda_ectd_3_2_2.yaml",
        "profile_id": "FDA-ECTD-3.2.2",
        "authority": "US FDA CDER/CBER",
        "ectd_version": "3.2.2",
        "rule_id": "FDA-CRIT-0002",
        "title": "Missing US regional backbone",
        "description": "Proposed rule description for a controlled change.",
        "status": "implemented_independent_precheck",
        "regulatory_criterion": True,
        "severity": "ERROR",
        "source_ids": ["fda_validation_criteria"],
        "rationale": "Reviewer-confirmed interpretation required.",
        "author": "Rule Author",
        "proposed_sources": {},
    }


def test_safe_yaml_parse_and_profile_aware_validation():
    parsed = parse_rule_yaml(yaml.safe_dump(_draft()))
    assert parsed["rule_id"] == "FDA-CRIT-0002"
    bad = _draft()
    bad["source_ids"] = ["MADE_UP"]
    assert any("Unknown source IDs" in x for x in validate_rule_draft(bad))
    with pytest.raises(ValueError, match="Unknown source"):
        parse_rule_yaml(yaml.safe_dump(bad))


def test_yaml_python_object_tags_are_not_constructed():
    with pytest.raises(ValueError):
        parse_rule_yaml("!!python/object/apply:os.system ['echo unsafe']")


def test_version_history_comparison_and_persistence(tmp_path):
    store = empty_studio()
    item = create_rule_draft(store, _draft(), created_at="2026-12-10T00:00:00+00:00")
    assert item["version"] == 1
    update_rule_draft(store, item["draft_id"], {"title": "Revised title"},
                      "Rule Author", updated_at="2026-12-11T00:00:00+00:00")
    assert item["version"] == 2
    assert item["history"][-1]["changed_fields"] == ["title"]
    comparison = compare_rule_draft(item)
    assert comparison["change_kind"] == "update"
    assert any(x["field"] == "title" for x in comparison["changes"])
    path = save_studio(store, tmp_path / "studio.json")
    assert load_studio(path)["drafts"][0]["version"] == 2


def test_regression_and_independent_review_gates_export(tmp_path):
    store = empty_studio()
    item = create_rule_draft(store, _draft())
    assert len(default_regression_spec(item)["cases"]) >= 3
    record_studio_regression(store, item["draft_id"], outcome="Pass",
                             run_reference="CI-123", recorded_by="Author")
    submit_rule_for_review(store, item["draft_id"], "Author")
    with pytest.raises(ValueError, match="cannot approve"):
        decide_rule_review(store, item["draft_id"], decision="Approved",
                           reviewer="Rule Author", note="Self approval")
    decide_rule_review(store, item["draft_id"], decision="Approved",
                        reviewer="Independent Reviewer", note="Reviewed")
    rendered = export_approved_profile_patch(item)
    patch = yaml.safe_load(rendered)
    assert patch["rule"]["rule_id"] == "FDA-CRIT-0002"
    assert "not been applied" in patch["release_note"]
    destination = tmp_path / "rule-patch.yaml"
    export_approved_profile_patch(item, destination)
    assert destination.exists()


def test_current_version_requires_its_own_passing_regression():
    store = empty_studio()
    item = create_rule_draft(store, _draft())
    record_studio_regression(store, item["draft_id"], outcome="Pass",
                             run_reference="CI-1", recorded_by="Author")
    update_rule_draft(store, item["draft_id"], {"description": "Changed"},
                      "Author")
    with pytest.raises(ValueError, match="current draft version"):
        submit_rule_for_review(store, item["draft_id"], "Author")


def test_approved_draft_is_locked_and_can_be_forked():
    store = empty_studio()
    item = create_rule_draft(store, _draft())
    record_studio_regression(store, item["draft_id"], outcome="Pass",
                             run_reference="CI-1", recorded_by="Author")
    submit_rule_for_review(store, item["draft_id"], "Author")
    decide_rule_review(store, item["draft_id"], decision="Approved",
                       reviewer="Reviewer", note="Approved")
    with pytest.raises(ValueError, match="only reviewer-approved"):
        update_rule_draft(store, item["draft_id"], {"title": "Change"}, "Author")
    fork = fork_rule_draft(store, item["draft_id"], "New Author")
    assert fork["draft_status"] == "Draft"
    assert fork["version"] == 1
