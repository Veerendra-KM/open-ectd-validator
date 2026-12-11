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
    assert result["summary"]["added_lines"] >= 1
    assert result["summary"]["removed_lines"] >= 1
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
