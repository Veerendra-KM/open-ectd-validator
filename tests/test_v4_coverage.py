from pathlib import Path
from open_ectd_validator.v4.coverage import (
    build_v4_rule_coverage_report,
    render_v4_rule_coverage_markdown,
    write_v4_rule_coverage_reports,
)

def test_v1_7_coverage_report_lists_all_rules_and_status_counts():
    report = build_v4_rule_coverage_report()
    assert report["source_guide_version"] == "1.7"
    assert report["total_rules"] == 85
    assert sum(report["status_counts"].values()) == 85
    assert {row["rule_id"] for row in report["rules"]} == {
        f"eCTD4-{number:03d}" for number in range(1, 86)
    }
    markdown = render_v4_rule_coverage_markdown(report)
    assert "eCTD4-085" in markdown
    assert "requires_history" in markdown

def test_v1_7_coverage_report_exports_json_markdown_and_csv(tmp_path: Path):
    json_path, markdown_path, csv_path = write_v4_rule_coverage_reports(tmp_path)
    assert json_path.is_file()
    assert markdown_path.is_file()
    assert csv_path.is_file()
    assert "85" in json_path.read_text(encoding="utf-8")
    assert "Rule-by-rule inventory" in markdown_path.read_text(encoding="utf-8")
    assert "eCTD4-001" in csv_path.read_text(encoding="utf-8")
