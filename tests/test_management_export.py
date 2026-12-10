from open_ectd_validator.dashboard import build_dashboard_metrics
from open_ectd_validator.management_export import (
    render_management_dashboard_html, write_management_csv, write_management_html,
)


def sample_metrics():
    reports = [
        {"generated_at": "2026-12-09T09:00:00+00:00", "findings": [
            {"severity": "ERROR", "rule_id": "R-1", "path": "0001/m1/a.xml"}
        ]},
        {"generated_at": "2026-12-10T09:00:00+00:00", "findings": [
            {"finding_id": "f1", "severity": "ERROR", "rule_id": "R-1", "path": "0001/m1/a.xml"},
            {"finding_id": "f2", "severity": "WARNING", "rule_id": "R-2", "path": "0002/m3/b.xml"},
        ]},
    ]
    store = {"resolutions": {
        "f1": {
            "status": "Resolved", "reviewer": "Reviewer A",
            "created_at": "2026-12-10T08:00:00+00:00",
            "resolved_at": "2026-12-10T10:00:00+00:00",
        },
        "f2": {"status": "Open", "reviewer": "Reviewer B"},
    }}
    return build_dashboard_metrics(reports, store)


def test_heatmap_and_sequence_trend_include_module_and_severity_counts():
    metrics = sample_metrics()
    assert {"sequence": "0001", "module": "M1", "count": 1} in metrics["module_heatmap"]
    assert {"sequence": "0002", "module": "M3", "count": 1} in metrics["module_heatmap"]
    row = next(x for x in metrics["sequence_trend"] if x["run"] == 2 and x["sequence"] == "0002")
    assert row["warnings"] == 1
    assert row["errors"] == 0


def test_reviewer_performance_includes_completion_and_turnaround():
    metrics = sample_metrics()
    reviewer = next(x for x in metrics["reviewer_performance"] if x["reviewer"] == "Reviewer A")
    assert reviewer["assigned"] == 1
    assert reviewer["resolved"] == 1
    assert reviewer["resolution_rate_pct"] == 100.0
    assert reviewer["avg_turnaround_hours"] == 2.0
    assert reviewer["median_turnaround_hours"] == 2.0


def test_management_html_is_self_contained_and_contains_dashboard_sections():
    html = render_management_dashboard_html(sample_metrics())
    assert "Finding trends by sequence" in html
    assert "Sequence × module heatmap" in html
    assert "Reviewer performance" in html
    assert "<svg" in html
    assert "reviewerFilter" in html
    assert "Not a regulatory compliance score" in html


def test_management_html_escapes_untrusted_reviewer_name():
    metrics = sample_metrics()
    metrics["reviewer_performance"][0]["reviewer"] = "<script>alert(1)</script>"
    html = render_management_dashboard_html(metrics)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_management_csv_contains_each_analytics_section(tmp_path):
    destination = tmp_path / "management.csv"
    write_management_csv(sample_metrics(), destination)
    data = destination.read_text(encoding="utf-8-sig")
    for section in ("sequence_trend", "module_heatmap", "reviewer_performance", "rule_frequency"):
        assert section in data


def test_management_html_writer_creates_standalone_file(tmp_path):
    destination = tmp_path / "dashboard.html"
    write_management_html(sample_metrics(), destination)
    assert destination.exists()
    assert "Management Dashboard" in destination.read_text(encoding="utf-8")


def test_management_csv_neutralizes_spreadsheet_formulas(tmp_path):
    metrics = sample_metrics()
    metrics["reviewer_performance"][0]["reviewer"] = "=HYPERLINK(\"https://example.invalid\")"
    destination = tmp_path / "safe.csv"
    write_management_csv(metrics, destination)
    data = destination.read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in data
