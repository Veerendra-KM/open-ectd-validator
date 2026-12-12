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
        <component><priorityNumber value="{priority}">
          <contextOfUse>
            <id root="{context_id}"/>
            <code code="ich_2.5" codeSystem="2.16.840.1.113883.3.989.2.2.1.1.1"/>
            <statusCode code="{status}"/>
            <keyword><code code="ich_keyword_type_1" codeSystem="2.16.840.1.113883.3.989.2.2.1.2.1"/></keyword>
            <derivedFrom><documentReference><id root="{document_id}"/></documentReference></derivedFrom>
          </contextOfUse>
        </priorityNumber></component>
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

    assert payload["source_guide_version"] == "1.5"
    assert payload["target_release_baseline"] == "1.7"
    assert payload["release_verification"] == "pending_v1_7_appendix2_diff"
    assert len(rules) >= 30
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
    assert result.source_guide_version == "1.5"
    assert result.release_verification == "pending_v1_7_appendix2_diff"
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
