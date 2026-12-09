from pathlib import Path

from open_ectd_validator.validator import validate_submission


def test_valid_xml_has_no_well_formedness_finding(tmp_path: Path) -> None:
    (tmp_path / "index.xml").write_text("<root><item/></root>", encoding="utf-8")

    findings = validate_submission(tmp_path)

    assert not [finding for finding in findings if finding.rule_id == "XML-WF-001"]


def test_malformed_xml_is_reported(tmp_path: Path) -> None:
    (tmp_path / "index.xml").write_text("<root>", encoding="utf-8")

    findings = validate_submission(tmp_path)

    assert len(findings) == 1
    assert findings[0].rule_id == "XML-WF-001"
    assert findings[0].severity == "ERROR"
