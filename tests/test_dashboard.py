from datetime import datetime, timezone

from open_ectd_validator.dashboard import build_dashboard_metrics, calculate_quality_score
from open_ectd_validator.history import load_report_history, save_report_snapshot
from open_ectd_validator.resolution import update_resolution


def test_quality_score_uses_transparent_configurable_weights():
    findings = [
        {"severity": "ERROR", "review": {"status": "Open"}},
        {"severity": "WARNING", "review": {"status": "Resolved"}},
    ]
    score = calculate_quality_score(findings)
    assert score["penalty"] == 5.5
    assert score["score"] == 94.5
    custom = calculate_quality_score(findings, {
        "severity_weights": {"ERROR": 10, "WARNING": 4},
        "status_multipliers": {"Open": 1, "Resolved": 0.5},
    })
    assert custom["penalty"] == 12
    assert "not a regulatory compliance" in custom["disclaimer"].lower()


def test_score_is_clamped_and_empty_report_is_not_implicitly_compliant():
    result = calculate_quality_score([{"severity": "ERROR"}] * 30)
    assert result["score"] == 0
    assert calculate_quality_score([])["score"] == 100


def test_dashboard_counts_review_status_and_top_rules():
    findings = [
        {"finding_id": "a", "rule_id": "R1", "severity": "ERROR", "path": "0001/m1/a.xml"},
        {"finding_id": "b", "rule_id": "R1", "severity": "WARNING", "path": "0002/m3/b.xml"},
        {"finding_id": "c", "rule_id": "R2", "severity": "ERROR", "path": "0002/m3/c.xml"},
    ]
    store = {"resolutions": {
        "a": {"status": "Open", "reviewer": "Alex"},
        "b": {"status": "Resolved", "reviewer": "Sam"},
        "c": {"status": "In Review", "reviewer": "Alex"},
    }}
    report = {
        "generated_at": "2026-12-10T10:00:00+00:00",
        "summary": {"total_findings": 3, "errors": 2, "warnings": 1, "information": 0},
        "findings": findings,
    }
    result = build_dashboard_metrics([report], store)
    assert result["review_status"] == {"Open": 1, "In Review": 1, "Resolved": 1, "Accepted": 0}
    assert result["top_rules"][0] == {"rule_id": "R1", "count": 2}
    assert result["by_module"] == [{"module": "M1", "count": 1}, {"module": "M3", "count": 2}]
    assert result["reviewer_workload"][0]["reviewer"] == "Alex"


def test_dashboard_sequence_trend_compares_multiple_snapshots():
    before = {"generated_at": "2026-12-09", "findings": [
        {"path": "0001/m1/a.xml", "severity": "ERROR"}
    ]}
    after = {"generated_at": "2026-12-10", "findings": [
        {"path": "0001/m1/a.xml", "severity": "ERROR"},
        {"path": "0002/m3/b.xml", "severity": "WARNING"},
    ]}
    result = build_dashboard_metrics([before, after])
    assert result["run_count"] == 2
    assert any(row["run"] == 1 and row["sequence"] == "0001" and row["count"] == 1 for row in result["sequence_trend"])
    assert any(row["run"] == 2 and row["sequence"] == "0002" and row["count"] == 1 for row in result["sequence_trend"])


def test_snapshot_history_is_stored_outside_submission(tmp_path):
    submission = tmp_path / "submission"
    submission.mkdir()
    report = {"generated_at": "2026-12-10T10:00:00+00:00", "findings": []}
    saved = save_report_snapshot(submission, report)
    assert submission not in saved.parents
    assert load_report_history(submission) == [report]


def test_resolution_timestamp_is_recorded_and_cleared_on_reopen():
    stamp = datetime(2026, 12, 10, tzinfo=timezone.utc)
    store = update_resolution({"resolutions": {}}, "f1", status="In Review", updated_at=stamp)
    resolved = update_resolution(store, "f1", status="Resolved", updated_at=stamp)
    assert resolved["resolutions"]["f1"]["resolved_at"] == stamp.isoformat()
    reopened = update_resolution(resolved, "f1", status="Open", updated_at=stamp)
    assert reopened["resolutions"]["f1"]["resolved_at"] is None
