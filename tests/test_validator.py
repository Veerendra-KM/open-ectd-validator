from pathlib import Path
import hashlib

from open_ectd_validator.validator import validate_submission


XSD = """<?xml version="1.0"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:element name="root">
    <xs:complexType>
      <xs:sequence>
        <xs:element name="item" type="xs:string"/>
      </xs:sequence>
    </xs:complexType>
  </xs:element>
</xs:schema>
"""


def test_valid_xml_has_no_well_formedness_finding(tmp_path: Path) -> None:
    (tmp_path / "payload.xml").write_text("<root><item>ok</item></root>", encoding="utf-8")
    findings = validate_submission(tmp_path)
    assert not [finding for finding in findings if finding.rule_id == "XML-WF-001"]


def test_malformed_xml_is_reported(tmp_path: Path) -> None:
    (tmp_path / "payload.xml").write_text("<root>", encoding="utf-8")
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "XML-WF-001" for finding in findings)


def test_xsd_validation_passes_for_valid_document(tmp_path: Path) -> None:
    xml = tmp_path / "payload.xml"
    xsd = tmp_path / "test.xsd"
    xml.write_text("<root><item>ok</item></root>", encoding="utf-8")
    xsd.write_text(XSD, encoding="utf-8")
    findings = validate_submission(tmp_path, xsd, xml)
    assert not [finding for finding in findings if finding.rule_id == "XSD-002"]


def test_xsd_validation_reports_invalid_document(tmp_path: Path) -> None:
    xml = tmp_path / "payload.xml"
    xsd = tmp_path / "test.xsd"
    xml.write_text("<root><unexpected/></root>", encoding="utf-8")
    xsd.write_text(XSD, encoding="utf-8")
    findings = validate_submission(tmp_path, xsd, xml)
    assert any(finding.rule_id == "XSD-002" for finding in findings)


def test_missing_leaf_reference_is_reported(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "index.xml").write_text(
        '<ectd xmlns:xlink="http://www.w3.org/1999/xlink"><leaf ID="leaf-1" xlink:href="m1/missing.pdf"/></ectd>',
        encoding="utf-8",
    )
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "REF-001" for finding in findings)


def test_existing_leaf_reference_is_not_reported(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    document = sequence / "m1"
    document.mkdir(parents=True)
    (document / "label.pdf").write_bytes(b"test")
    (sequence / "index.xml").write_text(
        '<ectd xmlns:xlink="http://www.w3.org/1999/xlink"><leaf ID="leaf-1" xlink:href="m1/label.pdf"/></ectd>',
        encoding="utf-8",
    )
    findings = validate_submission(tmp_path)
    assert not [finding for finding in findings if finding.rule_id == "REF-001"]


def test_reference_cannot_escape_submission_root(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "index.xml").write_text(
        '<ectd xmlns:xlink="http://www.w3.org/1999/xlink"><leaf ID="leaf-1" xlink:href="../../outside.pdf"/></ectd>',
        encoding="utf-8",
    )
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "REF-002" for finding in findings)


def test_sequence_without_index_is_reported(tmp_path: Path) -> None:
    (tmp_path / "0000").mkdir()
    (tmp_path / "0001").mkdir()
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "SEQ-001" for finding in findings)


def test_duplicate_leaf_ids_are_reported_within_sequence(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "index.xml").write_text(
        '<root><leaf ID="same"/><leaf ID="same"/></root>',
        encoding="utf-8",
    )
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "LIFE-001" for finding in findings)


def test_matching_index_md5_passes(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    index = sequence / "index.xml"
    index.write_text("<root/>", encoding="utf-8")
    digest = hashlib.md5(index.read_bytes()).hexdigest()
    (sequence / "index-md5.txt").write_text(digest + "  index.xml\n", encoding="ascii")
    findings = validate_submission(tmp_path)
    assert not [finding for finding in findings if finding.rule_id.startswith("MD5-") and finding.severity == "ERROR"]


def test_mismatched_index_md5_is_reported(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "index.xml").write_text("<root/>", encoding="utf-8")
    (sequence / "index-md5.txt").write_text("0" * 32, encoding="ascii")
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "MD5-003" for finding in findings)


def test_missing_checksum_is_informational(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "index.xml").write_text("<root/>", encoding="utf-8")
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "MD5-000" and finding.severity == "INFO" for finding in findings)


def test_sequence_number_gap_is_informational(tmp_path: Path) -> None:
    for name in ("0000", "0002"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "index.xml").write_text("<root/>", encoding="utf-8")
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "SEQ-002" and finding.severity == "INFO" for finding in findings)
