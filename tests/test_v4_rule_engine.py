from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from open_ectd_validator.v4.rule_engine import (
    load_v4_rule_catalog,
    validate_v4_ich_rules,
)


def _valid_message(document_path="m2/clinical.pdf", *, status="active", priority="1"):
    unit_id = str(uuid.uuid4())
    submission_id = str(uuid.uuid4())
    application_id = str(uuid.uuid4())
    context_id = str(uuid.uuid4())
    document_id = str(uuid.uuid4())
    return f"""<?xml version="1.0" encoding="UTF-8"?>
    <PORP_IN000001UV xmlns="urn:hl7-org:v3">
      <controlActProcess><subject><submissionUnit>
        <id root="{unit_id}"/>
        <code code="regional_sub_unit_1" codeSystem="2.16.840.1.113883.3.989.1.1"/>
        <statusCode code="active"/>
        <component><priorityNumber value="{priority}"/>
          <contextOfUse>
            <id root="{context_id}"/>
            <code code="ich_2.5" codeSystem="2.16.840.1.113883.3.989.2.2.1.1.1"/>
            <statusCode code="{status}"/>
            <referencedBy typeCode="REFR"><keyword><code code="ich_keyword_type_1" codeSystem="2.16.840.1.113883.3.989.2.2.1.2.1"/></keyword></referencedBy>
            <derivedFrom><documentReference><id root="{document_id}"/></documentReference></derivedFrom>
          </contextOfUse>
        </component>
        <componentOf1>
          <sequenceNumber value="1"/>
          <submission>
            <id><item root="{submission_id}"/></id>
            <code code="ich_submission_type_1" codeSystem="2.16.840.1.113883.3.989.1.2"/>
            <componentOf><application>
              <id><item root="{application_id}"/></id>
              <code code="ich_application_type_1" codeSystem="2.16.840.1.113883.3.989.1.3"/>
              <component><document>
                <id root="{document_id}"/>
                <title value="Clinical overview"/>
                <text mediaType="application/pdf" integrityCheckAlgorithm="SHA256">
                  <reference value="{document_path}"/>
                  <integrityCheck value="0123456789abcdef"/>
                </text>
              </document></component>
            </application></componentOf>
          </submission>
        </componentOf1>
      </submissionUnit></subject></controlActProcess>
    </PORP_IN000001UV>"""


def test_rule_catalog_records_source_version_and_explicit_release_boundary():
    payload, rules = load_v4_rule_catalog()

    assert payload["source_guide_version"] == "1.7"
    assert payload["target_release_baseline"] == "1.7"
    assert payload["release_verification"] == "verified_against_ich_v1_7_uploaded_official_package"
    assert len(rules) == 85
    assert "eCTD4-051" in {rule.rule_id for rule in rules}


def test_ich_rule_engine_executes_core_rules_on_valid_message(tmp_path: Path):
    package = tmp_path / "package"
    sequence_folder = package / "1"
    (sequence_folder / "m2").mkdir(parents=True)
    document_bytes = b"%PDF-1.7 test"
    (sequence_folder / "m2" / "clinical.pdf").write_bytes(document_bytes)
    message = sequence_folder / "submissionunit.xml"
    xml = _valid_message().replace(
        "0123456789abcdef", hashlib.sha256(document_bytes).hexdigest()
    )
    message.write_text(xml, encoding="utf-8")
    (sequence_folder / "sha256.txt").write_text(
        f"{hashlib.sha256(message.read_bytes()).hexdigest()}  submissionunit.xml\n",
        encoding="utf-8",
    )

    result = validate_v4_ich_rules(
        message,
        target_implementation_guide_version="1.7",
        submission_root=package,
    )

    assert result.findings == ()
    assert result.passed
    assert result.source_guide_version == "1.7"
    assert result.release_verification == "verified_against_ich_v1_7_uploaded_official_package"
    assert "eCTD4-051" in result.executed_rule_ids
    assert "eCTD4-014" in result.skipped_rule_ids
    assert result.schema_validated_separately is False
    assert result.coverage_status == "partial"


def test_ich_rule_engine_identifies_core_business_rule_failures(tmp_path: Path):
    message = tmp_path / "submissionunit.xml"
    message.write_text(_valid_message(document_path=""), encoding="utf-8")

    result = validate_v4_ich_rules(
        message, target_implementation_guide_version="1.7"
    )
    triggered = {finding.rule_id for finding in result.findings}

    assert "eCTD4-050" in triggered
    assert "eCTD4-051" not in triggered
    assert not result.passed


def test_ich_rule_engine_checks_local_document_path_and_rejects_escape(tmp_path: Path):
    package = tmp_path / "package"
    sequence_folder = package / "1"
    sequence_folder.mkdir(parents=True)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"not in package")
    message = sequence_folder / "submissionunit.xml"
    message.write_text(
        _valid_message(document_path="../../outside.pdf"), encoding="utf-8"
    )
    (sequence_folder / "sha256.txt").write_text(
        f"{hashlib.sha256(message.read_bytes()).hexdigest()}  submissionunit.xml\n",
        encoding="utf-8",
    )

    result = validate_v4_ich_rules(
        message,
        target_implementation_guide_version="1.7",
        submission_root=package,
    )

    assert "eCTD4-051" in {finding.rule_id for finding in result.findings}


def test_ich_rule_engine_reports_well_formed_xml_failure(tmp_path: Path):
    message = tmp_path / "broken.xml"
    message.write_text("<submissionUnit>", encoding="utf-8")

    result = validate_v4_ich_rules(
        message, target_implementation_guide_version="1.7"
    )

    assert result.findings[0].rule_id == "eCTD4-001"
    assert result.error_count == 1


def test_package_validator_flags_submission_and_document_checksum_mismatches(tmp_path: Path):
    from open_ectd_validator.v4.package_validation import validate_v4_submission_package

    package = tmp_path / "package"
    sequence_folder = package / "1"
    (sequence_folder / "m2").mkdir(parents=True)
    (sequence_folder / "m2" / "clinical.pdf").write_bytes(b"actual document bytes")
    message = sequence_folder / "submissionunit.xml"
    message.write_text(_valid_message(), encoding="utf-8")
    (sequence_folder / "sha256.txt").write_text(
        f"{'0' * 64}  submissionunit.xml\\n", encoding="utf-8"
    )

    findings = validate_v4_submission_package(package, message)
    triggered = {finding.rule_id for finding in findings}

    assert "eCTD4-062" in triggered
    assert "eCTD4-064" in triggered


def test_package_validator_enforces_ich_filename_and_folder_limits(tmp_path: Path):
    from open_ectd_validator.v4.package_validation import validate_v4_submission_package

    package = tmp_path / "package"
    sequence_folder = package / "1"
    long_folder = "f" * 65
    long_name = "d" * 61 + ".pdf"
    target = sequence_folder / long_folder / long_name
    target.parent.mkdir(parents=True)
    target.write_bytes(b"file")
    message = sequence_folder / "submissionunit.xml"
    xml = _valid_message(document_path=f"{long_folder}/{long_name}")
    message.write_text(xml, encoding="utf-8")
    (sequence_folder / "sha256.txt").write_text(
        f"{hashlib.sha256(message.read_bytes()).hexdigest()}  submissionunit.xml\\n",
        encoding="utf-8",
    )

    findings = validate_v4_submission_package(package, message)
    triggered = {finding.rule_id for finding in findings}

    assert "eCTD4-065" in triggered
    assert "eCTD4-066" in triggered


def test_v1_7_catalog_has_all_85_unique_appendix_rule_ids():
    _payload, rules = load_v4_rule_catalog()
    ids = [rule.rule_id for rule in rules]
    assert len(ids) == 85
    assert len(set(ids)) == 85
    assert {f"eCTD4-{number:03d}" for number in range(1, 86)} - set(ids) == set()


def test_v1_7_keyword_definition_rules_and_study_id_title_format(tmp_path: Path):
    message = tmp_path / "keyword-definition.xml"
    xml = _valid_message().replace(
        "</application>",
        """<referencedBy><keywordDefinition>
          <code code="ich_keyword_type_8" codeSystem="2.16.840.1.113883.3.989.2.2.1.5.2"/>
          <statusCode code="active"/>
          <value><item code="STUDY1" codeSystem="2.16.840.1.113883.3">
            <displayName value="Study001_$Title A"/>
          </item></value>
        </keywordDefinition></referencedBy></application>""",
    )
    message.write_text(xml, encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    assert not {finding.rule_id for finding in result.findings} & {
        "eCTD4-052", "eCTD4-054", "eCTD4-056", "eCTD4-057",
        "eCTD4-058", "eCTD4-073", "eCTD4-083",
    }


def test_v1_7_keyword_definition_invalid_study_format_and_oid_are_reported(tmp_path: Path):
    message = tmp_path / "bad-keyword-definition.xml"
    xml = _valid_message().replace(
        "</application>",
        """<referencedBy><keywordDefinition>
          <code code="ich_keyword_type_8" codeSystem="not-an-oid"/>
          <statusCode code="active"/>
          <value><item code="STUDY1" codeSystem="2.16.840.1.113883.3">
            <displayName value="StudyWithoutSeparator"/>
          </item></value>
        </keywordDefinition></referencedBy></application>""",
    )
    message.write_text(xml, encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    triggered = {finding.rule_id for finding in result.findings}
    assert "eCTD4-073" in triggered
    assert "eCTD4-083" in triggered


def test_v1_7_detects_document_not_referenced_by_context(tmp_path: Path):
    message = tmp_path / "orphan-document.xml"
    xml = _valid_message().replace(
        '<id root="', '<id root="', 1
    )
    # Change only the Document Reference identifier, not the Document id.
    import re
    xml = re.sub(
        r'(<documentReference><id root=")[^"]+',
        r'\g<1>unreferenced-document',
        xml,
    )
    message.write_text(xml, encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    assert "eCTD4-082" in {finding.rule_id for finding in result.findings}


def test_v1_7_detects_duplicate_keyword_types_and_document_update_conflict(tmp_path: Path):
    message = tmp_path / "duplicate-keyword-update-conflict.xml"
    xml = _valid_message().replace(
        "</referencedBy>",
        """<keyword><code code="ich_keyword_type_1" codeSystem="2.16.840.1.113883.3.989.2.2.1.2.1"/></keyword></referencedBy>""",
        1,
    )
    xml = xml.replace(
        "<document>",
        '<document updateMode="R">',
    )
    message.write_text(xml, encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    triggered = {finding.rule_id for finding in result.findings}
    assert "eCTD4-072" in triggered
    assert "eCTD4-085" in triggered


def test_v1_7_checks_sequence_cardinality_and_priority_cardinality(tmp_path: Path):
    message = tmp_path / "duplicate-cardinality.xml"
    xml = _valid_message().replace(
        '<priorityNumber value="1"/>',
        '<priorityNumber value="1"/><priorityNumber value="2"/>',
    ).replace(
        '<sequenceNumber value="1"/>',
        '<sequenceNumber value="1"/><sequenceNumber value="2"/>',
    )
    message.write_text(xml, encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    triggered = {finding.rule_id for finding in result.findings}
    assert "eCTD4-016" in triggered
    assert "eCTD4-019" in triggered


def test_v1_7_partial_oid_checks_are_executed_and_reported_as_partial(tmp_path: Path):
    message = tmp_path / "invalid-oids.xml"
    xml = _valid_message().replace(
        'codeSystem="2.16.840.1.113883.3.989.1.1"',
        'codeSystem="not-an-oid"',
    ).replace(
        'codeSystem="2.16.840.1.113883.3.989.1.2"',
        'codeSystem="not-an-oid"',
    )
    message.write_text(xml, encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    triggered = {finding.rule_id for finding in result.findings}
    assert "eCTD4-009" in triggered
    assert "eCTD4-037" in triggered
    assert "eCTD4-009" in result.partial_rule_ids
    assert result.coverage_status == "partial"


def test_v1_7_document_checksum_syntax_is_checked_separately_from_package_bytes(tmp_path: Path):
    message = tmp_path / "checksum-syntax.xml"
    message.write_text(_valid_message(), encoding="utf-8")
    result = validate_v4_ich_rules(message, target_implementation_guide_version="1.7")
    assert "eCTD4-049" in {finding.rule_id for finding in result.findings}
    assert "eCTD4-049" in result.partial_rule_ids


def test_v1_7_schema_valid_fixture_passes_selected_message_rule_checks():
    fixture = Path(__file__).parent / "fixtures" / "v4_0" / "ich_v17_valid_message.xml"
    result = validate_v4_ich_rules(fixture, target_implementation_guide_version="1.7")
    assert result.findings == ()
    assert "eCTD4-017" in result.executed_rule_ids
    assert "eCTD4-019" in result.executed_rule_ids
