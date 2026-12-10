from pathlib import Path

from open_ectd_validator.models import Finding
from open_ectd_validator.profiles import load_profile
from open_ectd_validator.rule_engine import execute_profile


ROOT = Path(__file__).resolve().parents[1]


def test_engine_runs_only_registered_implemented_rules_and_reports_coverage(tmp_path):
    profile = load_profile(ROOT / "profiles" / "fda_ectd_3_2_2.yaml")
    result = execute_profile(
        profile,
        tmp_path,
        handlers={
            "FDA-CRIT-0002": lambda context: [Finding(
                rule_id="FDA-CRIT-0002", severity="ERROR",
                message="Missing regional backbone", path="0000/us-regional.xml",
            )]
        },
        generic_rule_ids=frozenset({"SEQ-001", "MD5-003"}),
    )

    statuses = {item.rule_id: item.status for item in result.executions}
    assert statuses["SEQ-001"] == "executed"
    assert statuses["MD5-003"] == "executed"
    assert statuses["FDA-CRIT-0002"] == "executed"
    assert statuses["FDA-VAL-001"] == "skipped_not_implemented"
    assert statuses["FDA-M1-001"] == "skipped_not_implemented"
    assert len(result.findings) == 1
    assert result.findings[0].source.startswith("Specifications for eCTD Validation Criteria")
    assert result.findings[0].category == "Regulatory rule"
    assert result.summary["executed"] == 11


def test_engine_does_not_claim_implemented_rule_passed_without_handler(tmp_path):
    profile = load_profile(ROOT / "profiles" / "fda_ectd_3_2_2.yaml")
    result = execute_profile(profile, tmp_path)
    execution = next(
        item for item in result.executions if item.rule_id == "FDA-CRIT-0002"
    )
    assert execution.status == "skipped_no_handler"
    assert not result.findings


def test_engine_reports_missing_local_configuration_without_passing_rule(tmp_path):
    profile = load_profile(ROOT / "profiles" / "eu_ectd_3_2_2.yaml")
    result = execute_profile(
        profile,
        tmp_path,
        handlers={"DTD-002": lambda context: None},
    )
    execution = next(item for item in result.executions if item.rule_id == "DTD-002")
    assert execution.status == "skipped_missing_configuration"


def test_engine_converts_handler_exception_to_diagnostic(tmp_path):
    profile = load_profile(ROOT / "profiles" / "fda_ectd_3_2_2.yaml")

    def broken(_context):
        raise RuntimeError("fixture failure")

    result = execute_profile(
        profile, tmp_path, handlers={"FDA-CRIT-0002": broken}
    )
    execution = next(
        item for item in result.executions if item.rule_id == "FDA-CRIT-0002"
    )
    assert execution.status == "failed"
    assert result.findings[0].rule_id == "ENGINE-001"
    assert "fixture failure" in result.findings[0].technical_detail


def test_engine_does_not_execute_planned_or_reference_only_rules(tmp_path):
    profile = load_profile(ROOT / "profiles" / "eu_ectd_3_2_2.yaml")
    calls = []
    result = execute_profile(
        profile,
        tmp_path,
        handlers={
            "ICH-SEQ-001": lambda context: calls.append("should-not-run") or []
        },
    )
    assert calls == []
    assert all(
        item.status == "skipped_not_implemented"
        for item in result.executions
        if item.rule_id == "ICH-SEQ-001" or item.rule_id == "EU-VAL-001"
    )



def test_generic_profile_rule_can_use_a_registered_local_precheck_handler(tmp_path):
    profile = load_profile(ROOT / "profiles" / "eu_ectd_3_2_2.yaml")
    result = execute_profile(
        profile,
        tmp_path,
        handlers={"DTD-001": lambda context: []},
    )
    execution = next(item for item in result.executions if item.rule_id == "DTD-001")
    assert execution.status == "executed"
    assert execution.execution_mode == "generic_precheck"


def test_engine_executes_profile_embedded_declarative_rule_without_python_handler(tmp_path):
    from dataclasses import replace

    profile = load_profile(ROOT / "profiles" / "fda_ectd_3_2_2.yaml")
    executable = {
        "rule_id": "FDA-CRIT-0002",
        "severity": "ERROR",
        "message": "Missing US regional backbone",
        "recommendation": "Include us-regional.xml.",
        "predicate": {"operator": "path_missing", "path": "us-regional.xml"},
    }
    rules = tuple(
        replace(rule, executable_rule=executable)
        if rule.rule_id == "FDA-CRIT-0002" else rule
        for rule in profile.rules
    )
    profile = replace(profile, rules=rules)
    result = execute_profile(profile, tmp_path)
    execution = next(x for x in result.executions if x.rule_id == "FDA-CRIT-0002")
    assert execution.status == "executed"
    assert len([x for x in result.findings if x.rule_id == "FDA-CRIT-0002"]) == 1
    (tmp_path / "us-regional.xml").write_text("<root/>", encoding="utf-8")
    clean = execute_profile(profile, tmp_path)
    assert not [x for x in clean.findings if x.rule_id == "FDA-CRIT-0002"]


def test_fda_lifecycle_xpath_prechecks_run_across_all_sequence_indexes(tmp_path):
    profile = load_profile(ROOT / "profiles" / "fda_ectd_3_2_2.yaml")
    sequence = tmp_path / "0001"
    sequence.mkdir()
    (sequence / "index.xml").write_text(
        '<root xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<leaf ID="new" operation="New" modified-file="old.xml" xlink:href="new.xml"/>'
        '<leaf ID="replace" operation="Replace" xlink:href="replacement.xml"/>'
        '<leaf ID="delete" operation="Delete" modified-file="removed.xml"/>'
        '<leaf ID="missing-op"/>'
        '<leaf ID="delete-path" operation="Delete" xlink:href="orphan.pdf"/>'
        '<leaf ID="long-path" operation="New" xlink:href="' + ('a' * 231) + '.pdf" title="Long"/>'
        '<leaf ID="bad-path" operation="New" xlink:href="bad name.pdf" title="Bad"/>'
        '<leaf ID="no-title" operation="New" xlink:href="no-title.pdf"/>'
        '</root>', encoding="utf-8",
    )
    result = execute_profile(profile, tmp_path)
    statuses = {item.rule_id: item.status for item in result.executions}
    findings = {item.rule_id for item in result.findings}
    for rule_id in ("FDA-CRIT-1034", "FDA-CRIT-1068",
                    "FDA-CRIT-1136", "FDA-CRIT-1170", "FDA-CRIT-1051",
                    "FDA-CRIT-1085", "FDA-CRIT-1102", "FDA-CRIT-1289"):
        assert statuses[rule_id] == "executed"
        assert rule_id in findings
