from pathlib import Path

import pytest

from open_ectd_validator.spec_comparator import (
    compare_specification_versions,
    extract_document,
    render_comparison_html,
    write_comparison_csv,
    write_comparison_html,
    write_comparison_json,
)


def test_compare_reports_added_removed_modified_text_and_section(tmp_path: Path):
    old = tmp_path / "old.md"
    new = tmp_path / "new.md"
    old.write_text(
        "# 1 Scope\nThis guidance applies to v1.\n\n"
        "## 2 Validation criteria\nCriterion FDA-CRIT-0002 is High.\n"
        "Effective date: 2025-01-01\n",
        encoding="utf-8",
    )
    new.write_text(
        "# 1 Scope\nThis guidance applies to v2.\n\n"
        "## 2 Validation criteria\nCriterion FDA-CRIT-0002 is Critical.\n"
        "Criterion FDA-CRIT-1306 is High.\n"
        "Effective date: 2026-04-01\n",
        encoding="utf-8",
    )
    report = compare_specification_versions(old, new)
    assert report["summary"]["identical_content"] is False
    assert report["summary"]["changed_sections"] == 2
    assert report["summary"]["candidate_criteria_added"] == ["FDA-CRIT-1306"]
    assert report["summary"]["candidate_dates_added"] == ["2026-04-01"]
    assert any(
        item.get("criterion_id") == "FDA-CRIT-0002"
        for item in report["knowledge_base_traceability"]
    )
    assert any(
        item.get("criterion_id") == "FDA-CRIT-1306"
        for item in report["knowledge_base_traceability"]
    )
    assert any(item["change_type"] == "modified" for item in report["change_hunks"])
    assert report["review_status"] == "Pending human regulatory review"
    assert report["interpretation"]["regulatory_impact_confirmed"] is False
    semantic = report["semantic_classification"]
    assert semantic["review_status"] == "Pending human regulatory review"
    assert semantic["category_counts"]["modified_validation_criterion"] >= 1
    assert semantic["regulatory_impact_confirmed"] is False


def test_identical_documents_have_no_hunks(tmp_path: Path):
    first = tmp_path / "a.txt"
    second = tmp_path / "b.txt"
    first.write_text("Same specification\nLine two\n", encoding="utf-8")
    second.write_text("Same specification\nLine two\n", encoding="utf-8")
    report = compare_specification_versions(first, second)
    assert report["summary"]["identical_content"] is True
    assert report["change_hunks"] == []
    assert report["summary"]["changed_sections"] == 0


def test_extract_html_xml_and_hash(tmp_path: Path):
    html = tmp_path / "spec.html"
    html.write_text("<html><h1>Section 1</h1><p>Updated text</p></html>", encoding="utf-8")
    extracted = extract_document(html)
    assert "Section 1" in extracted["text"]
    assert "Updated text" in extracted["text"]
    assert len(extracted["sha256"]) == 64

    xml = tmp_path / "spec.xml"
    xml.write_text("<root><criterion>FDA-CRIT-0002</criterion></root>", encoding="utf-8")
    assert "FDA-CRIT-0002" in extract_document(xml)["text"]


def test_reject_unsupported_and_malformed_documents(tmp_path: Path):
    unsupported = tmp_path / "spec.exe"
    unsupported.write_bytes(b"not a spec")
    with pytest.raises(ValueError, match="Unsupported file type"):
        extract_document(unsupported)

    malformed = tmp_path / "broken.xml"
    malformed.write_text("<root>", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed XML"):
        extract_document(malformed)


def test_report_exports_and_html_escapes_untrusted_text(tmp_path: Path):
    old = tmp_path / "old.txt"
    new = tmp_path / "new.txt"
    old.write_text("1 Scope\nOld text\n", encoding="utf-8")
    new.write_text("1 Scope\n<script>alert(1)</script>\nNew text\n", encoding="utf-8")
    report = compare_specification_versions(old, new)
    html = render_comparison_html(report)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html

    json_path = write_comparison_json(report, tmp_path / "report.json")
    html_path = write_comparison_html(report, tmp_path / "report.html")
    csv_path = write_comparison_csv(report, tmp_path / "report.csv")
    assert json_path.exists() and html_path.exists() and csv_path.exists()
    assert "section,change_type" in csv_path.read_text(encoding="utf-8-sig")


def test_scanned_pdf_reports_missing_optional_extraction_dependency(tmp_path: Path, monkeypatch):
    # A valid PDF fixture is not required here. The optional dependency boundary
    # is exercised by isolating the import statement only when pypdf is absent.
    import builtins
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "pypdf":
            raise ImportError("simulated missing optional dependency")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    pdf = tmp_path / "spec.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(ValueError, match="optional 'documents'"):
        extract_document(pdf)



def test_xml_dtd_and_entity_declarations_are_rejected(tmp_path: Path):
    xml = tmp_path / "with-dtd.xml"
    xml.write_text(
        '<!DOCTYPE root [<!ENTITY x "expanded">]><root>&x;</root>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="does not process DTD"):
        extract_document(xml)


def test_csv_export_neutralizes_spreadsheet_formulas(tmp_path: Path):
    old = tmp_path / "old.txt"
    new = tmp_path / "new.txt"
    old.write_text("1 Scope\nOld text\n", encoding="utf-8")
    new.write_text("1 Scope\n=HYPERLINK(\"https://example.com\",\"click\")\n", encoding="utf-8")
    report = compare_specification_versions(old, new)
    output = write_comparison_csv(report, tmp_path / "safe.csv")
    exported = output.read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in exported
