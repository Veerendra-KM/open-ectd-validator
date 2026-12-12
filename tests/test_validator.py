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
    assert any(finding.rule_id == "MD5-000" and finding.severity == "WARNING" for finding in findings)


def test_sequence_number_gap_is_informational(tmp_path: Path) -> None:
    for name in ("0000", "0002"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "index.xml").write_text("<root/>", encoding="utf-8")
    findings = validate_submission(tmp_path)
    assert any(finding.rule_id == "SEQ-002" and finding.severity == "INFO" for finding in findings)



def test_fda_criterion_2_reports_missing_us_regional_xml(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    findings = validate_submission(tmp_path, include_fda_criterion_2=True)
    criterion = [item for item in findings if item.rule_id == "FDA-CRIT-0002"]
    assert len(criterion) == 1
    assert criterion[0].severity == "ERROR"
    assert criterion[0].path == "0000/us-regional.xml"
    assert "High" in criterion[0].message


def test_fda_criterion_2_passes_when_us_regional_xml_exists(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "us-regional.xml").write_text("<us-regional/>", encoding="utf-8")
    findings = validate_submission(tmp_path, include_fda_criterion_2=True)
    assert not [item for item in findings if item.rule_id == "FDA-CRIT-0002"]


def test_fda_criterion_2_is_opt_in_for_generic_validation(tmp_path: Path) -> None:
    (tmp_path / "0000").mkdir()
    findings = validate_submission(tmp_path)
    assert not [item for item in findings if item.rule_id == "FDA-CRIT-0002"]


def test_fda_criterion_2_checks_each_sequence(tmp_path: Path) -> None:
    for name in ("0000", "0001"):
        (tmp_path / name).mkdir()
    (tmp_path / "0000" / "us-regional.xml").write_text("<us-regional/>", encoding="utf-8")
    findings = validate_submission(tmp_path, include_fda_criterion_2=True)
    criterion = [item for item in findings if item.rule_id == "FDA-CRIT-0002"]
    assert [item.path for item in criterion] == ["0001/us-regional.xml"]


def test_eu_precheck_reports_missing_regional_backbone(tmp_path: Path) -> None:
    (tmp_path / "0000").mkdir()
    findings = validate_submission(tmp_path, include_eu_m1_precheck=True)
    rule = [item for item in findings if item.rule_id == "EU-M1-001"]
    assert len(rule) == 1
    assert rule[0].severity == "ERROR"
    assert rule[0].path == "0000/eu-regional.xml"


def test_eu_precheck_checks_each_sequence(tmp_path: Path) -> None:
    for name in ("0000", "0001"):
        (tmp_path / name).mkdir()
    (tmp_path / "0000" / "eu-regional.xml").write_text("<eu-backbone/>", encoding="utf-8")
    findings = validate_submission(tmp_path, include_eu_m1_precheck=True)
    rule = [item for item in findings if item.rule_id == "EU-M1-001"]
    assert [item.path for item in rule] == ["0001/eu-regional.xml"]


def test_eu_dtd_validation_passes_with_local_companion_module(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    xml = sequence / "eu-regional.xml"
    xml.write_text("<eu-backbone><m1-eu/></eu-backbone>", encoding="utf-8")
    dtd_dir = tmp_path / "dtd"
    dtd_dir.mkdir()
    (dtd_dir / "eu-envelope.mod").write_text(
        "<!ELEMENT eu-backbone (m1-eu)>\n<!ELEMENT m1-eu EMPTY>\n",
        encoding="utf-8",
    )
    dtd = dtd_dir / "eu-regional.dtd"
    dtd.write_text(
        '<!ENTITY % envelope SYSTEM "eu-envelope.mod">\n%envelope;\n',
        encoding="utf-8",
    )
    findings = validate_submission(
        tmp_path, include_eu_m1_precheck=True, eu_dtd_path=dtd
    )
    assert not [item for item in findings if item.rule_id in {"DTD-001", "DTD-002"}]


def test_eu_dtd_validation_reports_invalid_regional_xml(tmp_path: Path) -> None:
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "eu-regional.xml").write_text("<eu-backbone><wrong/></eu-backbone>", encoding="utf-8")
    dtd = tmp_path / "eu-regional.dtd"
    dtd.write_text(
        "<!ELEMENT eu-backbone (m1-eu)>\n<!ELEMENT m1-eu EMPTY>\n",
        encoding="utf-8",
    )
    findings = validate_submission(
        tmp_path, include_eu_m1_precheck=True, eu_dtd_path=dtd
    )
    assert any(item.rule_id == "DTD-002" for item in findings)


def test_eu_precheck_is_opt_in_for_generic_validation(tmp_path: Path) -> None:
    (tmp_path / "0000").mkdir()
    findings = validate_submission(tmp_path)
    assert not [item for item in findings if item.rule_id.startswith("EU-M1-")]



def test_profile_engine_executes_fda_precheck_and_records_unsupported_rules(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "fda_ectd_3_2_2.yaml"
    (tmp_path / "0000").mkdir()
    execution_log = []
    findings = validate_submission(
        tmp_path, profile_path=profile, execution_log=execution_log
    )
    assert any(item.rule_id == "FDA-CRIT-0002" for item in findings)
    assert any(item["rule_id"] == "FDA-CRIT-0002" and item["status"] == "executed"
               for item in execution_log)
    assert any(item["rule_id"] == "FDA-VAL-001" and item["status"] == "skipped_not_implemented"
               for item in execution_log)


def test_profile_engine_uses_selected_eu_dtd_and_reports_missing_configuration(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "eu_ectd_3_2_2.yaml"
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "eu-regional.xml").write_text("<eu-backbone/>", encoding="utf-8")
    execution_log = []
    findings = validate_submission(
        tmp_path, profile_path=profile, execution_log=execution_log
    )
    assert not [item for item in findings if item.rule_id == "EU-M1-001"]
    assert any(item["rule_id"] == "EU-M1-001" and item["status"] == "executed"
               for item in execution_log)
    assert any(item["rule_id"] == "DTD-002" and item["status"] == "skipped_missing_configuration"
               for item in execution_log)



def test_profile_engine_executes_eu_dtd_rules_when_local_package_is_selected(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "eu_ectd_3_2_2.yaml"
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "eu-regional.xml").write_text("<eu-backbone/>", encoding="utf-8")
    dtd = tmp_path / "eu-regional.dtd"
    dtd.write_text("<!ELEMENT eu-backbone EMPTY>", encoding="utf-8")
    execution_log = []
    findings = validate_submission(
        tmp_path, profile_path=profile, eu_dtd_path=dtd,
        execution_log=execution_log,
    )
    statuses = {item["rule_id"]: item["status"] for item in execution_log}
    assert statuses["DTD-001"] == "executed"
    assert statuses["DTD-002"] == "executed"
    assert not [item for item in findings if item.rule_id in {"DTD-001", "DTD-002"}]



def test_profile_engine_reports_eu_dtd_conformance_blocked_by_invalid_schema(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "eu_ectd_3_2_2.yaml"
    sequence = tmp_path / "0000"
    sequence.mkdir()
    (sequence / "eu-regional.xml").write_text("<eu-backbone/>", encoding="utf-8")
    invalid_dtd = tmp_path / "invalid.dtd"
    invalid_dtd.write_text("<!ELEMENT", encoding="utf-8")
    execution_log = []
    findings = validate_submission(
        tmp_path, profile_path=profile, eu_dtd_path=invalid_dtd,
        execution_log=execution_log,
    )
    assert any(item.rule_id == "DTD-001" and item.severity == "ERROR" for item in findings)
    assert any(item.rule_id == "DTD-002" and item.severity == "WARNING" for item in findings)



def test_selected_v4_profile_does_not_apply_v3_sequence_and_leaf_checks(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "fda_ectd_4_0.yaml"
    (tmp_path / "0000").mkdir()
    execution_log = []
    findings = validate_submission(
        tmp_path, profile_path=profile, execution_log=execution_log,
        include_fda_criterion_2=True, include_eu_m1_precheck=True,
    )
    assert not [item for item in findings if item.rule_id.startswith(("SEQ-", "MD5-", "REF-", "FDA-CRIT-", "EU-M1-"))]
    assert all(
        item["status"] == "skipped_not_implemented"
        for item in execution_log
    )



def test_fda_criterion_1306_scoped_precheck_finds_unreferenced_m1_file(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "fda_ectd_3_2_2.yaml"
    sequence = tmp_path / "0000"
    module = sequence / "m1"
    module.mkdir(parents=True)
    (module / "referenced.pdf").write_bytes(b"referenced")
    (module / "orphan.pdf").write_bytes(b"orphan")
    (sequence / "index.xml").write_text(
        '<ectd xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<leaf ID="leaf-1" xlink:href="m1/referenced.pdf"/>'
        '</ectd>',
        encoding="utf-8",
    )
    execution_log = []
    findings = validate_submission(
        tmp_path, profile_path=profile, execution_log=execution_log
    )
    criterion = [item for item in findings if item.rule_id == "FDA-CRIT-1306"]
    assert len(criterion) == 1
    assert criterion[0].severity == "ERROR"
    assert criterion[0].path == "0000/m1/orphan.pdf"
    assert "M1-M5" in criterion[0].technical_detail
    assert "FDA Specifications for eCTD Validation Criteria 4.7" in criterion[0].source
    execution = next(item for item in execution_log if item["rule_id"] == "FDA-CRIT-1306")
    assert execution["status"] == "executed"
    assert execution["finding_count"] == 1


def test_fda_criterion_1306_does_not_flag_referenced_or_out_of_scope_files(tmp_path: Path) -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "fda_ectd_3_2_2.yaml"
    sequence = tmp_path / "0000"
    module = sequence / "m3"
    module.mkdir(parents=True)
    (module / "study.pdf").write_bytes(b"study")
    util = sequence / "util"
    util.mkdir()
    (util / "support.dtd").write_text("<!ELEMENT root EMPTY>", encoding="utf-8")
    (sequence / "index.xml").write_text(
        '<ectd xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<leaf ID="leaf-1" xlink:href="m3/study.pdf"/>'
        '</ectd>',
        encoding="utf-8",
    )
    findings = validate_submission(tmp_path, profile_path=profile)
    assert not [item for item in findings if item.rule_id == "FDA-CRIT-1306"]


def test_fda_criterion_1306_profile_status_is_independent_precheck() -> None:
    from open_ectd_validator.profiles import load_profile
    profile_path = Path(__file__).resolve().parents[1] / "profiles" / "fda_ectd_3_2_2.yaml"
    profile = load_profile(profile_path)
    rule = next(item for item in profile.rules if item.rule_id == "FDA-CRIT-1306")
    assert rule.status == "implemented_independent_precheck"
    assert rule.regulatory_criterion is True


def test_fda_criterion_4_reports_empty_submission_root(tmp_path: Path) -> None:
    from open_ectd_validator.validator import validate_fda_criterion_4

    findings = validate_fda_criterion_4(tmp_path)
    assert len(findings) == 1
    assert findings[0].rule_id == "FDA-CRIT-0004"
    assert findings[0].severity == "ERROR"


def test_fda_criterion_4_accepts_nested_submission_file(tmp_path: Path) -> None:
    from open_ectd_validator.validator import validate_fda_criterion_4

    nested = tmp_path / "0001" / "m1"
    nested.mkdir(parents=True)
    (nested / "document.pdf").write_bytes(b"fixture")
    assert validate_fda_criterion_4(tmp_path) == []


def test_fda_profile_exposes_criteria_3_to_7_with_truthful_statuses() -> None:
    from pathlib import Path
    from open_ectd_validator.profiles import load_profile

    profile = load_profile(Path(__file__).parents[1] / "profiles" / "fda_ectd_3_2_2.yaml")
    criteria = {rule.rule_id: rule for rule in profile.rules if rule.rule_id in {
        "FDA-CRIT-0003", "FDA-CRIT-0004", "FDA-CRIT-0005",
        "FDA-CRIT-0006", "FDA-CRIT-0007",
    }}
    assert len(criteria) == 5
    assert criteria["FDA-CRIT-0004"].status == "implemented_independent_precheck"
    assert all(criteria[f"FDA-CRIT-{number:04d}"].status == "not_implemented"
               for number in (3, 5, 6, 7))
