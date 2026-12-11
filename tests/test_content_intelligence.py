from pathlib import Path

import pytest

from open_ectd_validator.content_intelligence import (
    compare_pdf_documents, link_comparison_to_audit_trail,
)


def _make_pdf(path: Path, text: str, title: str):
    pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=600)
    writer.add_metadata({"/Title": title, "/Author": "Test Author"})
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = writer._add_object(DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    }))
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 30 550 Td ({safe}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as handle:
        writer.write(handle)


def test_pdf_comparison_detects_text_heading_table_and_metadata_changes(tmp_path):
    old = tmp_path / "original.pdf"
    new = tmp_path / "replacement.pdf"
    _make_pdf(old, "1 INTRODUCTION\nOLD STUDY TEXT\nParameter    Result\nA              10", "Original")
    _make_pdf(new, "1 INTRODUCTION\nUPDATED STUDY TEXT\nNEW SAFETY SECTION\nParameter    Result\nA              12", "Replacement")
    event = {
        "document_id": "doc-1", "sequence": "0002", "operation": "replace",
        "leaf_id": "leaf-2", "href": "m2/updated.pdf",
        "modified_file": "m2/original.pdf", "resolved_target": "m2/original.pdf",
        "status": "replaced",
    }
    result = compare_pdf_documents(old, new, lifecycle_event=event)
    assert result["status"] == "completed"
    assert result["lifecycle_link"]["document_id"] == "doc-1"
    assert result["summary"]["modified_blocks"] >= 1
    assert result["summary"]["metadata_fields_changed"] >= 1
    assert "NEW SAFETY SECTION" in result["heading_comparison"]["added"]
    assert result["table_comparison"]["detection"].startswith("heuristic")


def test_comparison_links_to_existing_review_audit_trail(tmp_path):
    old, new = tmp_path / "a.pdf", tmp_path / "b.pdf"
    _make_pdf(old, "BASE TEXT", "A")
    _make_pdf(new, "UPDATED TEXT", "B")
    comparison = compare_pdf_documents(old, new, lifecycle_event={
        "document_id": "doc-2", "sequence": "0003", "operation": "replace",
    })
    original = {"store_version": "1.0", "resolutions": {}, "audit_events": []}
    comparison["impact_assessment"] = {
        "assessment_id": "impact-1",
        "candidate_impacts": [{"module_id": "M3"}],
        "correlated_findings": [{"rule_id": "R-1"}],
    }
    linked = link_comparison_to_audit_trail(original, comparison, reviewer="Reviewer A", note="Reviewed")
    assert original["audit_events"] == []
    event = linked["audit_events"][0]
    assert event["event_type"] == "document_content_comparison_recorded"
    assert event["document_id"] == "doc-2"
    assert event["comparison_id"] == comparison["comparison_id"]
    assert event["original_sha256"]


def test_encrypted_pdf_is_not_misreported_as_no_change(tmp_path):
    pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    old = tmp_path / "encrypted.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt("secret")
    with old.open("wb") as handle:
        writer.write(handle)
    new = tmp_path / "plain.pdf"
    _make_pdf(new, "TEXT", "Plain")
    result = compare_pdf_documents(old, new)
    assert result["status"] == "not_comparable"
    assert any("encrypted" in item.lower() for item in result["limitations"])


def test_textless_pdf_is_marked_without_false_no_change(tmp_path):
    pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    old = tmp_path / "scanned.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    with old.open("wb") as handle:
        writer.write(handle)
    new = tmp_path / "plain.pdf"
    _make_pdf(new, "TEXT", "Plain")
    result = compare_pdf_documents(old, new)
    assert result["status"] == "text_layer_missing"
    assert result["text_comparison"]["status"] == "text_layer_missing"
    assert result["summary"]["added_lines"] == 0


def test_audit_link_requires_reviewer_and_comparison_id():
    with pytest.raises(ValueError, match="reviewer"):
        link_comparison_to_audit_trail({}, {"comparison_id": "x"}, reviewer=" ")


def test_page_comparison_keeps_page_specific_changes_and_page_count():
    from open_ectd_validator.content_intelligence import _page_comparison

    result = _page_comparison(
        [
            {"text": "UNCHANGED PAGE", "character_count": 14, "status": "text_extracted"},
            {"text": "OLD PAGE TWO", "character_count": 12, "status": "text_extracted"},
        ],
        [
            {"text": "UNCHANGED PAGE", "character_count": 14, "status": "text_extracted"},
            {"text": "NEW PAGE TWO", "character_count": 12, "status": "text_extracted"},
            {"text": "ADDED THIRD PAGE", "character_count": 16, "status": "text_extracted"},
        ],
    )
    assert result["summary"] == {
        "original_pages": 2, "replacement_pages": 3, "changed_pages": 2,
        "unchanged_pages": 1, "added_pages": 1, "removed_pages": 0,
        "unassessed_pages": 0,
    }
    assert result["pages"][0]["status"] == "unchanged"
    assert result["pages"][1]["status"] == "changed"
    assert result["pages"][2]["status"] == "added_page"
    assert result["page_details"][1]["changes"]


def test_structured_table_comparison_reports_cell_level_changes():
    from open_ectd_validator.content_intelligence import _compare_structured_tables

    old = {"status": "extracted", "pages": [{
        "page": 2, "tables": [{"table_index": 1, "rows": [
            ["Parameter", "Result"], ["A", "10"], ["B", "20"],
        ]}],
    }]}
    new = {"status": "extracted", "pages": [{
        "page": 2, "tables": [{"table_index": 1, "rows": [
            ["Parameter", "Result"], ["A", "12"], ["B", "20"],
        ]}],
    }]}
    result = _compare_structured_tables(old, new)
    assert result["summary"]["tables_modified"] == 1
    assert result["summary"]["cells_changed"] == 1
    assert result["changes"][0]["cell_changes"] == [{
        "row": 2, "column": 2, "original": "10", "replacement": "12",
    }]


def test_structured_table_comparison_identifies_added_and_removed_tables():
    from open_ectd_validator.content_intelligence import _compare_structured_tables

    result = _compare_structured_tables(
        {"status": "extracted", "pages": [{"page": 1, "tables": []}]},
        {"status": "extracted", "pages": [{"page": 1, "tables": [
            {"table_index": 1, "rows": [["A", "B"]]},
        ]}]},
    )
    assert result["summary"]["tables_added"] == 1
    assert result["changes"][0]["change_type"] == "table_added"


def test_structured_table_comparison_reports_missing_optional_dependency():
    from open_ectd_validator.content_intelligence import _compare_structured_tables

    result = _compare_structured_tables(
        {"status": "dependency_unavailable", "message": "install pdfplumber"},
        {"status": "extracted", "pages": []},
    )
    assert result["status"] == "unavailable"
    assert result["changes"] == []


def test_comparison_includes_page_and_table_sections(tmp_path, monkeypatch):
    import open_ectd_validator.content_intelligence as engine

    old, new = tmp_path / "old.pdf", tmp_path / "new.pdf"
    _make_pdf(old, "OLD CONTENT", "Old")
    _make_pdf(new, "NEW CONTENT", "New")
    monkeypatch.setattr(engine, "_extract_pdf_tables", lambda path: {
        "status": "extracted", "pages": [],
    })
    result = engine.compare_pdf_documents(old, new)
    assert result["page_comparison"]["summary"]["changed_pages"] == 1
    assert result["structured_table_comparison"]["status"] == "compared"
    assert "changed_pages" in result["summary"]
