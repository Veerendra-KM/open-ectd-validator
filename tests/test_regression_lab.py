import json
from pathlib import Path

import pytest
import yaml

from open_ectd_validator.regression_lab import (
    apply_approved_profile_patch, approve_release, empty_laboratory,
    evaluate_executable_rule, generate_fixture_manifest, render_regression_html,
    run_regression_suite, save_laboratory, store_regression_run,
    validate_executable_rule,
)


def _rule():
    return {
        "rule_id": "FDA-CRIT-0002",
        "severity": "ERROR",
        "message": "Missing US regional backbone",
        "predicate": {"operator": "path_missing", "path": "us-regional.xml"},
    }


def _fixtures(tmp_path):
    root = tmp_path / "fixtures"
    (root / "compliant").mkdir(parents=True)
    (root / "noncompliant").mkdir()
    (root / "out_of_scope").mkdir()
    (root / "historical_false_negative").mkdir()
    (root / "compliant" / "us-regional.xml").write_text("<root/>")
    (root / "historical_false_negative" / "us-regional.xml").write_text("<root/>")
    return root


def test_executable_rule_uses_allowlisted_predicate_only(tmp_path):
    root = tmp_path / "submission"
    root.mkdir()
    assert evaluate_executable_rule(_rule(), root)["triggered"] is True
    (root / "us-regional.xml").write_text("<root/>")
    assert evaluate_executable_rule(_rule(), root)["triggered"] is False
    bad = _rule()
    bad["predicate"]["operator"] = "python_eval"
    assert validate_executable_rule(bad)
    with pytest.raises(ValueError, match="Unsupported predicate"):
        evaluate_executable_rule(bad, root)


def test_fixture_manifest_generation_requires_every_fixture():
    spec = {"rule_id": "FDA-CRIT-0002", "cases": [
        {"case_id": "POS", "expected": "Pass"},
        {"case_id": "NEG", "expected": "Fail"},
    ]}
    with pytest.raises(ValueError, match="required"):
        generate_fixture_manifest(spec, {"POS": "compliant"})
    manifest = generate_fixture_manifest(
        spec, {"POS": "compliant", "NEG": "noncompliant"},
        {"POS": [], "NEG": ["FDA-CRIT-0002"]},
    )
    assert manifest["cases"][1]["baseline_findings"] == ["FDA-CRIT-0002"]


def test_run_compares_historical_and_proposed_outcomes_and_classifies_errors(tmp_path):
    root = _fixtures(tmp_path)
    spec = {"rule_id": "FDA-CRIT-0002", "cases": [
        {"case_id": "GOOD", "expected": "Pass"},
        {"case_id": "BAD", "expected": "Fail"},
        {"case_id": "BOUNDARY", "expected": "Pass"},
        {"case_id": "MISS", "expected": "Fail"},
    ]}
    manifest = generate_fixture_manifest(
        spec,
        {"GOOD": "compliant", "BAD": "noncompliant", "BOUNDARY": "out_of_scope",
         "MISS": "historical_false_negative"},
        {"GOOD": ["FDA-CRIT-0002"], "BAD": [], "BOUNDARY": [], "MISS": []},
    )
    proposed = _rule()
    report = run_regression_suite(manifest=manifest, fixture_root=root,
                                  proposed_rule=proposed)
    assert report["false_positive_count"] == 1
    assert report["false_negative_count"] == 1
    assert report["unexpected_finding_count"] == 2
    assert report["counts"]["TRUE_POSITIVE"] == 1
    assert report["baseline_mode"] == "historical_observations"
    assert report["results"][0]["changed_from_old"] is True
    assert len(report["results"][0]["fixture_sha256"]) == 64
    html = render_regression_html(report)
    assert "FALSE_NEGATIVE" in html
    assert "<script>" not in html


def test_release_requires_clean_report_and_independent_approval(tmp_path):
    root = _fixtures(tmp_path)
    spec = {"rule_id": "FDA-CRIT-0002", "cases": [
        {"case_id": "GOOD", "expected": "Pass"},
        {"case_id": "BAD", "expected": "Fail"},
    ]}
    manifest = generate_fixture_manifest(spec, {"GOOD": "compliant", "BAD": "noncompliant"})
    report = run_regression_suite(manifest=manifest, fixture_root=root, proposed_rule=_rule(),
                                  draft_record={"draft_id": "RULE-TEST", "version": 1, "author": "Rule Author", "rule_id": "FDA-CRIT-0002",
                                                "draft_status": "Approved", "profile_path": "profile.yaml",
                                                "profile_id": "TEST", "title": "Updated title",
                                                "status": "implemented_independent_precheck",
                                                "regulatory_criterion": True,
                                                "description": "Updated description",
                                                "source_ids": ["SRC"], "proposed_sources": {},
                                                "executable_rule": _rule(),
                                                "approval": {"decision": "Approved", "draft_version": 1}})
    assert report["release_candidate"] is True
    lab = empty_laboratory()
    store_regression_run(lab, report)
    with pytest.raises(ValueError, match="cannot approve the release"):
        approve_release(lab, report["run_id"], reviewer="Rule Author", note="Self release")
    release = approve_release(lab, report["run_id"], reviewer="Independent",
                              note="Regression evidence reviewed")
    assert release["profile_updated"] is False
    path = tmp_path / "profile.yaml"
    profile = {
        "profile_id": "TEST", "name": "Test", "authority": "Test Authority",
        "ectd_version": "3.2.2", "module_1_version": "1",
        "description": "Test profile", "sources": {"SRC": {
            "title": "Test spec", "version": "1", "url": "https://example.org/spec"
        }},
        "rules": [{"rule_id": "FDA-CRIT-0002", "title": "Old title",
                   "status": "implemented_independent_precheck",
                   "regulatory_criterion": True, "description": "Existing rule",
                   "source_ids": ["SRC"]}],
    }
    path.write_text(yaml.safe_dump(profile), encoding="utf-8")
    applied = apply_approved_profile_patch(lab, release["release_id"], path)
    updated = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert updated["rules"][0]["executable_rule"] == _rule()
    assert updated["rules"][0]["title"] == "Updated title"
    assert updated["rules"][0]["description"] == "Updated description"
    assert Path(applied["backup_path"]).exists()
    assert applied["profile_updated"] is True
    with pytest.raises(ValueError, match="already been applied"):
        apply_approved_profile_patch(lab, release["release_id"], path)


def test_failed_regression_cannot_be_approved_for_release(tmp_path):
    root = _fixtures(tmp_path)
    spec = {"rule_id": "FDA-CRIT-0002", "cases": [
        {"case_id": "BAD", "expected": "Fail"},
    ]}
    manifest = generate_fixture_manifest(spec, {"BAD": "compliant"})
    report = run_regression_suite(manifest=manifest, fixture_root=root, proposed_rule=_rule())
    lab = empty_laboratory()
    store_regression_run(lab, report)
    with pytest.raises(ValueError, match="clean regression"):
        approve_release(lab, report["run_id"], reviewer="Reviewer", note="Approve")


def test_old_and_proposed_declarative_rules_are_both_executed(tmp_path):
    root = _fixtures(tmp_path)
    manifest = generate_fixture_manifest(
        {"rule_id": "FDA-CRIT-0002", "cases": [
            {"case_id": "GOOD", "expected": "Pass"},
            {"case_id": "BAD", "expected": "Fail"},
        ]},
        {"GOOD": "compliant", "BAD": "noncompliant"},
    )
    old_rule = {
        "rule_id": "FDA-CRIT-0002", "severity": "ERROR",
        "predicate": {"operator": "path_exists", "path": "us-regional.xml"},
    }
    report = run_regression_suite(
        manifest=manifest, fixture_root=root, old_rule=old_rule,
        proposed_rule=_rule(),
    )
    assert report["baseline_mode"] == "declarative_rule"
    assert report["changed_outcome_count"] == 2


def test_release_can_add_new_rule_with_complete_reviewed_metadata(tmp_path):
    root = _fixtures(tmp_path)
    (root / "compliant" / "test.xml").write_text("<root/>", encoding="utf-8")
    rule = {
        "rule_id": "NEW-RULE-01", "severity": "WARNING",
        "message": "Missing local test file",
        "predicate": {"operator": "path_missing", "path": "test.xml"},
    }
    manifest = generate_fixture_manifest(
        {"rule_id": "NEW-RULE-01", "cases": [
            {"case_id": "GOOD", "expected": "Pass"},
            {"case_id": "BAD", "expected": "Fail"},
        ]},
        {"GOOD": "compliant", "BAD": "noncompliant"},
    )
    draft = {
        "draft_id": "RULE-NEW", "version": 1, "author": "Author",
        "draft_status": "Approved", "profile_path": "profile.yaml",
        "profile_id": "TEST", "rule_id": "NEW-RULE-01",
        "title": "New local file rule", "status": "implemented_independent_precheck",
        "regulatory_criterion": True, "description": "Controlled new rule",
        "source_ids": ["SRC"], "proposed_sources": {},
        "executable_rule": rule,
        "approval": {"decision": "Approved", "draft_version": 1},
    }
    report = run_regression_suite(manifest=manifest, fixture_root=root,
                                  proposed_rule=rule, draft_record=draft)
    lab = empty_laboratory()
    store_regression_run(lab, report)
    release = approve_release(lab, report["run_id"], reviewer="Independent",
                              note="New rule reviewed")
    profile_path = tmp_path / "profile.yaml"
    profile = {
        "profile_id": "TEST", "name": "Test", "authority": "Test Authority",
        "ectd_version": "3.2.2", "module_1_version": "1",
        "description": "Test profile",
        "sources": {"SRC": {"title": "Spec", "version": "1", "url": "https://example.org/spec"}},
        "rules": [{"rule_id": "OLD", "title": "Old", "status": "planned",
                   "regulatory_criterion": True, "description": "Old rule",
                   "source_ids": ["SRC"]}],
    }
    profile_path.write_text(yaml.safe_dump(profile), encoding="utf-8")
    apply_approved_profile_patch(lab, release["release_id"], profile_path)
    updated = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
    assert any(item["rule_id"] == "NEW-RULE-01" for item in updated["rules"])
