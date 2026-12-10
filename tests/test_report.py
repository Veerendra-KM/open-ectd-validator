import csv
import json
from datetime import datetime, timezone

from open_ectd_validator.models import Finding
from open_ectd_validator.report import (
    REPORT_DISCLAIMER,
    build_report,
    render_html_report,
    write_csv_report,
    write_html_report,
    write_json_report,
)


def sample_findings():
    return [
        Finding(
            rule_id="XSD-002",
            severity="ERROR",
            message="Element is invalid: <bad>",
            path="0000/m1.xml",
            recommendation="Correct the element.",
            line=12,
            column=7,
            category="XSD validation",
            source="Local XSD",
            technical_detail="domain=SCHEMASV",
        ),
        Finding(
            rule_id="SEQ-002",
            severity="INFO",
            message="Sequence numbering gap.",
            path=".",
            recommendation="Confirm sequence history.",
        ),
        Finding(
            rule_id="REF-001",
            severity="WARNING",
            message="Missing referenced file.",
            path="0000/index.xml",
        ),
    ]


def test_report_summary_sorting_and_deterministic_timestamp(tmp_path):
    stamp = datetime(2026, 12, 10, tzinfo=timezone.utc)
    report = build_report(sample_findings(), tmp_path, generated_at=stamp)
    assert report["summary"]["total_findings"] == 3
    assert report["summary"]["errors"] == 1
    assert report["summary"]["warnings"] == 1
    assert report["summary"]["information"] == 1
    assert report["summary"]["unique_rules_triggered"] == 3
    assert report["summary"]["result"] == "FINDINGS_REPORTED"
    assert report["findings"][0]["rule_id"] == "XSD-002"
    assert report["findings"][0]["line"] == 12
    assert report["generated_at"] == "2026-12-10T00:00:00+00:00"
    assert report["disclaimer"] == REPORT_DISCLAIMER


def test_empty_report_is_not_a_compliance_pass(tmp_path):
    report = build_report([], tmp_path)
    assert report["summary"]["result"] == "NO_FINDINGS_FROM_SELECTED_CHECKS"
    assert report["summary"]["total_findings"] == 0
    assert "not confirmation" in report["disclaimer"]


def test_json_report_is_machine_readable(tmp_path):
    report = build_report(sample_findings(), tmp_path)
    output = write_json_report(report, tmp_path / "report.json")
    parsed = json.loads(output.read_text(encoding="utf-8"))
    assert parsed["findings"][0]["rule_id"] == "XSD-002"


def test_csv_report_contains_actionable_columns(tmp_path):
    report = build_report(sample_findings(), tmp_path)
    output = write_csv_report(report, tmp_path / "report.csv")
    with output.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["rule_id"] == "XSD-002"
    assert rows[0]["line"] == "12"
    assert rows[0]["recommendation"] == "Correct the element."


def test_html_report_escapes_untrusted_finding_text(tmp_path):
    report = build_report(sample_findings(), tmp_path)
    rendered = render_html_report(report)
    assert "&lt;bad&gt;" in rendered
    assert "<bad>" not in rendered
    output = write_html_report(report, tmp_path / "report.html")
    assert output.exists()
    html_text = output.read_text(encoding="utf-8")
    assert "Detailed findings" in html_text
    assert "XSD validation" in html_text
    assert "Local XSD" in html_text


def test_report_retains_technical_source_context(tmp_path):
    report = build_report(sample_findings(), tmp_path)
    finding = report["findings"][0]
    assert finding["source"] == "Local XSD"
    assert finding["technical_detail"] == "domain=SCHEMASV"
    assert finding["category"] == "XSD validation"

def test_csv_export_neutralizes_spreadsheet_formulas(tmp_path):
    malicious = Finding(
        rule_id="=HYPERLINK(\"https://example.invalid\")",
        severity="WARNING",
        message="+CMD|' /C calc'!A0",
        path="@SUM(1,1)",
    )
    report = build_report([malicious], tmp_path)
    output = write_csv_report(report, tmp_path / "safe.csv")
    with output.open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["rule_id"].startswith("'=")
    assert row["message"].startswith("'+")
    assert row["path"].startswith("'@")



def test_category_inference_and_explicit_category():
    from open_ectd_validator.diagnostics import classify_finding
    assert classify_finding(Finding("REF-001", "ERROR", "missing")) == "File references"
    explicit = Finding("REF-001", "ERROR", "missing", category="Custom category")
    assert classify_finding(explicit) == "Custom category"


def test_duplicate_analysis_preserves_all_occurrences(tmp_path):
    first = Finding("REF-001", "ERROR", "missing file", path="0000/index.xml")
    second = Finding("REF-001", "ERROR", "missing file", path="0000\\index.xml")
    report = build_report([first, second], tmp_path)
    assert len(report["findings"]) == 2
    assert report["summary"]["duplicate_groups"] == 1
    assert report["summary"]["duplicate_occurrences"] == 1
    assert report["duplicate_groups"][0]["occurrence_count"] == 2
    assert report["findings"][0]["finding_id"] == report["findings"][1]["finding_id"]


def test_different_locations_are_not_grouped_as_duplicates():
    from open_ectd_validator.diagnostics import analyze_findings
    first = Finding("XSD-002", "ERROR", "invalid value", path="0000/a.xml", line=2)
    second = Finding("XSD-002", "ERROR", "invalid value", path="0000/a.xml", line=3)
    analysis = analyze_findings([first, second])
    assert len(analysis["findings"]) == 2
    assert analysis["duplicate_groups"] == []



def test_html_report_includes_profile_execution_coverage(tmp_path):
    report = build_report(sample_findings(), tmp_path)
    report["profile_execution"] = {
        "profile_path": "profiles/fda_ectd_3_2_2.yaml",
        "summary": {"executed": 2, "skipped_not_implemented": 4},
        "rules": [{
            "rule_id": "FDA-CRIT-0002",
            "title": "Missing us-regional.xml",
            "status": "executed",
            "execution_mode": "independent_precheck",
            "finding_count": 1,
            "detail": "Independent pre-check executed.",
        }, {
            "rule_id": "FDA-VAL-001",
            "title": "FDA validation catalogue",
            "status": "skipped_not_implemented",
            "execution_mode": "none",
            "finding_count": 0,
            "detail": "No validation result is claimed.",
        }],
    }
    rendered = render_html_report(report)
    assert "Regulatory profile execution" in rendered
    assert "FDA-CRIT-0002" in rendered
    assert "skipped_not_implemented" in rendered
    assert "profiles/fda_ectd_3_2_2.yaml" in rendered



def test_reports_include_regulatory_context_in_html_and_csv(tmp_path):
    finding = Finding(
        rule_id="FDA-CRIT-1306",
        severity="ERROR",
        message="Unreferenced file",
        path="0000/m1/file.pdf",
        category="Regulatory rule",
    )
    report = build_report([finding], tmp_path)
    item = report["findings"][0]
    assert item["regulatory_context"]["criterion_id"] == "1306"
    assert item["regulatory_context"]["regulatory_severity"] == "High"

    rendered = render_html_report(report)
    assert "Regulatory context" in rendered
    assert "US FDA CDER/CBER" in rendered
    assert "Criterion 1306" in rendered
    assert "File inventory and placement" in rendered

    output = write_csv_report(report, tmp_path / "regulatory.csv")
    with output.open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["criterion_id"] == "1306"
    assert row["validation_group"] == "File checks"
    assert row["regulatory_severity"] == "High"
    assert row["domain_id"] == "FILE_INVENTORY"
    assert row["remediation_class"] == "Add or correct a backbone reference"
    assert row["source_url"].startswith("https://www.fda.gov/")



def test_report_includes_regulatory_vocabulary_analytics(tmp_path):
    findings = [
        Finding("FDA-CRIT-1306", "ERROR", "Unreferenced file", path="0000/m1/a.pdf"),
        Finding("REF-001", "WARNING", "Missing reference", path="0000/index.xml"),
    ]
    report = build_report(findings, tmp_path)
    domains = {item["domain"]: item["count"] for item in report["regulatory_summary"]["by_domain"]}
    assert domains["File inventory and placement"] == 1
    assert domains["File reference integrity"] == 1
    assert any(
        item["failure_mode"] == "Submitted object has no valid backbone reference"
        for item in report["regulatory_summary"]["by_failure_mode"]
    )
    rendered = render_html_report(report)
    assert "Regulatory vocabulary analytics" in rendered
    assert "By regulatory domain" in rendered
