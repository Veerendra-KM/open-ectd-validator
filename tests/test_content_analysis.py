from pathlib import Path

import pytest
from lxml import etree

from open_ectd_validator.content_analysis import (
    evaluate_xpath, inspect_pdf, interpret_lifecycle_operations,
)
from open_ectd_validator.regression_lab import (
    evaluate_executable_rule, validate_executable_rule,
)


def test_xpath_supports_namespaces_node_sets_and_text_values(tmp_path):
    (tmp_path / "index.xml").write_text(
        '<root xmlns="urn:test"><leaf id="A"/><leaf id="B"/></root>',
        encoding="utf-8",
    )
    nodes = evaluate_xpath(tmp_path, "index.xml", "//t:leaf", {"t": "urn:test"})
    assert len(nodes) == 2
    rule = {
        "rule_id": "XML-01", "severity": "ERROR",
        "predicate": {"operator": "xml_xpath_count_eq", "path": "index.xml",
                      "expression": "//t:leaf", "namespaces": {"t": "urn:test"}, "value": 2},
    }
    assert evaluate_executable_rule(rule, tmp_path)["triggered"] is True
    exists = dict(rule, predicate={**rule["predicate"], "operator": "xml_xpath_exists",
                                  "expression": "boolean(//t:leaf)"})
    assert evaluate_executable_rule(exists, tmp_path)["triggered"] is True
    text_rule = dict(rule, predicate={"operator": "xml_xpath_text_equals", "path": "index.xml",
                                      "expression": "string(//t:leaf[1]/@id)", "namespaces": {"t": "urn:test"}, "expected": "A"})
    assert evaluate_executable_rule(text_rule, tmp_path)["triggered"] is True


def test_xpath_rejects_external_document_functions_and_path_escape(tmp_path):
    (tmp_path / "index.xml").write_text("<root/>", encoding="utf-8")
    with pytest.raises(ValueError, match="External-document"):
        evaluate_xpath(tmp_path, "index.xml", "document('https://example.org/x')")
    with pytest.raises(ValueError, match="inside"):
        evaluate_xpath(tmp_path, "../outside.xml", "/*")


def test_pdf_analysis_extracts_metadata_pages_and_text_layer(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    writer.add_metadata({"/Title": "Clinical Study Report"})
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    resources = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    })
    page[NameObject("/Resources")] = writer._add_object(resources)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 200 Td (Clinical Study Report) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    with (tmp_path / "report.pdf").open("wb") as handle:
        writer.write(handle)

    result = inspect_pdf(tmp_path, "report.pdf")
    assert result["page_count"] == 1
    assert result["metadata"]["/Title"] == "Clinical Study Report"
    assert result["has_extractable_text"] is True
    assert result["analysis_mode"] == "embedded_text_layer_only"
    rule = {"rule_id": "PDF-01", "predicate": {
        "operator": "pdf_text_contains", "path": "report.pdf",
        "text": "clinical study report",
    }}
    assert evaluate_executable_rule(rule, tmp_path)["triggered"] is True


def test_lifecycle_interpreter_reports_operations_without_claiming_acceptance(tmp_path):
    index = tmp_path / "index.xml"
    index.write_text(
        '<root xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<leaf operation="new" xlink:href="new.pdf"/>'
        '<leaf operation="replace" modified-file="old.pdf" xlink:href="new2.pdf"/>'
        '<leaf operation="append" xlink:href="append.pdf"/>'
        '<leaf operation="delete" modified-file="remove.pdf"/>'
        '</root>', encoding="utf-8",
    )
    result = interpret_lifecycle_operations(index, ectd_version="3.2.2")
    assert result["operation_counts"] == {"append": 1, "delete": 1, "new": 1, "replace": 1}
    assert result["leaves"][1]["status"] == "prior_content_operation"
    assert result["leaves"][2]["notes"]
    assert result["limitations"]


def test_lifecycle_regression_predicate_is_allowlisted(tmp_path):
    index = tmp_path / "index.xml"
    index.write_text('<root><leaf operation="replace"/></root>', encoding="utf-8")
    rule = {"rule_id": "LIFE-01", "predicate": {
        "operator": "lifecycle_operation_count_eq", "path": "index.xml",
        "operation": "replace", "value": 1, "ectd_version": "3.2.2",
    }}
    assert not validate_executable_rule(rule)
    assert evaluate_executable_rule(rule, tmp_path)["triggered"] is True
