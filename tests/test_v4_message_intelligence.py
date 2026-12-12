from pathlib import Path

from open_ectd_validator.v4.controlled_vocabulary import V4VocabularyRegistry, Vocabulary
from open_ectd_validator.v4.lifecycle import analyze_v4_lifecycle, analyze_v4_relationships
from open_ectd_validator.v4.message_parser import parse_v4_message
from open_ectd_validator.v4.models import (
    V4ContextOfUse,
    V4DocumentReference,
    V4Message,
    V4SubmissionUnit,
)
from open_ectd_validator.v4.vocabulary_mapping import (
    V4VocabularyFieldMapping,
    load_v4_vocabulary_field_mappings,
    validate_v4_message_vocabularies,
)


ICH_COU_OID = "2.16.840.1.113883.3.989.2.2.1.1.6"


def _xml_message(
    *,
    context_id="cou-1",
    document_id="doc-1",
    code="ich_2.5",
    status="active",
    related_id=None,
    include_document=True,
    sequence=1,
    keyword_display_name=None,
):
    related = (
        f"<replacementOf><relatedContextOfUse><id root='{related_id}'/>"
        "</relatedContextOfUse></replacementOf>"
        if related_id else ""
    )
    document = (
        f"""<component><document><id root="{document_id}"/><title>Clinical overview</title>
        <text mediaType="application/pdf" language="en" integrityCheckAlgorithm="SHA256">
          <reference value="m2/5/clinical-overview.pdf"/>
          <integrityCheck>0123456789abcdef</integrityCheck>
        </text></document></component>"""
        if include_document else ""
    )
    keyword_definition = (
        f"""<referencedBy typeCode="REFR"><keywordDefinition>
          <code code="ich_keyword_type_8" codeSystem="2.16.840.1.113883.3.989.2.2.1.5.2"/>
          <statusCode code="active"/>
          <value><item code="study-1" codeSystem="2.16.840.1.113883.3">
            <displayName value="{keyword_display_name}"/>
          </item></value>
        </keywordDefinition></referencedBy>"""
        if keyword_display_name else ""
    )
    reference = (
        f"<derivedFrom><documentReference><id root='{document_id}'/>"
        "</documentReference></derivedFrom>"
        if document_id and status == "active" else ""
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
    <PORP_IN000001UV xmlns="urn:hl7-org:v3">
      <id root="message-1"/>
      <controlActProcess><subject><submissionUnit>
        <id root="unit-1"/>
        <code code="regional_sub_unit_type_1" codeSystem="2.16.840.1.113883.3.989.x.x.x"/>
        <component><priorityNumber value="3"/>
          <contextOfUse>
            <id root="{context_id}"/>
            <code code="{code}" codeSystem="{ICH_COU_OID}"/>
            <statusCode code="{status}"/>
            {related}
            {reference}
          </contextOfUse>
        </component>
        <componentOf1><sequenceNumber value="{sequence}"/><submission><componentOf><application>
          <id><item root="application-1" extension="APP-001"/></id>
          {document}
          {keyword_definition}
        </application></componentOf></submission></componentOf1>
        <componentOf2/>
      </submissionUnit></subject></controlActProcess>
    </PORP_IN000001UV>"""


def _message(contexts, documents=(), message_id="m", sequence=1):
    return V4Message(
        message_id=message_id,
        application_id="application-1",
        submission_unit=V4SubmissionUnit(
            submission_unit_id=f"unit-{sequence}",
            sequence_number=sequence,
            context_of_use=tuple(contexts),
            document_references=tuple(documents),
        ),
    )


def _context(
    context_id, document_id, *, code="ich_2.5", status="active",
    related=(), keywords=None,
):
    return V4ContextOfUse(
        context_of_use_id=context_id,
        document_reference_id=document_id,
        code=code,
        code_system=ICH_COU_OID,
        keywords=keywords or {},
        status_code=status,
        priority_number="1",
        related_context_of_use_ids=tuple(related),
    )


def test_parser_maps_real_rps_hierarchy_into_v4_models(tmp_path: Path):
    source = tmp_path / "submissionunit.xml"
    source.write_text(_xml_message(), encoding="utf-8")

    message = parse_v4_message(source, implementation_guide_version="1.7")

    assert message.message_id == "message-1"
    assert message.application_id == "application-1#APP-001"
    assert message.submission_unit.sequence_number == 1
    assert message.submission_unit.submission_unit_type == "regional_sub_unit_type_1"
    assert message.submission_unit.submission_unit_type_code_system == "2.16.840.1.113883.3.989.x.x.x"
    context = message.submission_unit.context_of_use[0]
    assert context.context_of_use_id == "cou-1"
    assert context.document_reference_id == "doc-1"
    assert context.priority_number == "3"
    assert context.code == "ich_2.5"
    assert context.code_system == ICH_COU_OID
    document = message.submission_unit.document_references[0]
    assert document.document_id == "doc-1"
    assert document.title == "Clinical overview"
    assert document.file_path == Path("m2/5/clinical-overview.pdf")
    assert document.checksum_algorithm == "SHA256"


def test_parser_rejects_xml_without_submission_unit(tmp_path: Path):
    source = tmp_path / "not-v4.xml"
    source.write_text("<root/>", encoding="utf-8")
    try:
        parse_v4_message(source)
    except ValueError as exc:
        assert "submissionUnit" in str(exc)
    else:
        raise AssertionError("Expected missing submissionUnit to be rejected.")


def test_relationship_checker_accepts_resolved_active_cou(tmp_path: Path):
    source = tmp_path / "valid.xml"
    source.write_text(_xml_message(), encoding="utf-8")
    message = parse_v4_message(source)

    result = analyze_v4_relationships([message])

    assert result.findings == ()
    assert result.known_document_ids == ("doc-1",)
    assert result.document_usage["doc-1"] == ("message-1:cou-1",)


def test_relationship_checker_flags_unresolved_document_reference(tmp_path: Path):
    source = tmp_path / "dangling.xml"
    source.write_text(_xml_message(include_document=False), encoding="utf-8")
    message = parse_v4_message(source)

    result = analyze_v4_relationships([message])

    assert "ICH4-COU-007" in {finding.rule_id for finding in result.findings}


def test_relationship_checker_flags_duplicate_cou_ids():
    duplicate = _context("cou-1", "doc-1")
    message = _message(
        [duplicate, duplicate],
        [V4DocumentReference("doc-1")],
    )

    result = analyze_v4_relationships([message])

    assert "ICH4-COU-002" in {finding.rule_id for finding in result.findings}


def test_relationship_checker_allows_suspended_cou_without_document():
    suspended = _context("cou-1", None, status="suspended")
    message = _message([suspended])

    result = analyze_v4_relationships([message])

    assert "ICH4-COU-003" not in {finding.rule_id for finding in result.findings}
    assert "ICH4-COU-004" not in {finding.rule_id for finding in result.findings}


def test_v4_lifecycle_replacement_obsoletes_prior_cou_without_document_level_operation():
    first = _message(
        [_context("cou-old", "doc-old")],
        [V4DocumentReference("doc-old")],
        message_id="message-1",
        sequence=1,
    )
    replacement = _message(
        [_context("cou-new", "doc-new", related=("cou-old",))],
        [V4DocumentReference("doc-new")],
        message_id="message-2",
        sequence=2,
    )

    result = analyze_v4_lifecycle([first, replacement])

    assert result.final_context_status == {"cou-old": "obsolete", "cou-new": "active"}
    assert [event.event for event in result.events] == ["created", "replaced"]
    assert result.events[1].related_context_ids == ("cou-old",)
    assert not result.findings


def test_v4_lifecycle_suspension_and_no_reactivation():
    first = _message([_context("cou-1", "doc-1")], [V4DocumentReference("doc-1")], "m1", 1)
    suspended = _message(
        [_context("cou-1", None, status="suspended")], message_id="m2", sequence=2
    )
    reactivation = _message(
        [_context("cou-1", "doc-2")], [V4DocumentReference("doc-2")], "m3", 3
    )

    result = analyze_v4_lifecycle([first, suspended, reactivation])

    assert result.final_context_status["cou-1"] == "suspended"
    assert "ICH4-LC-004" in {finding.rule_id for finding in result.findings}


def test_v4_lifecycle_rejects_replacement_that_changes_context_group():
    first = _message(
        [_context("cou-old", "doc-1", code="ich_2.5")],
        [V4DocumentReference("doc-1")], "m1", 1,
    )
    replacement = _message(
        [_context("cou-new", "doc-2", code="ich_2.4", related=("cou-old",))],
        [V4DocumentReference("doc-2")], "m2", 2,
    )

    result = analyze_v4_lifecycle([first, replacement])

    assert "ICH4-LC-007" in {finding.rule_id for finding in result.findings}
    assert result.final_context_status["cou-old"] == "active"


def test_document_reuse_is_tracked_across_contexts_and_messages():
    first = _message(
        [_context("cou-1", "shared-doc")],
        [V4DocumentReference("shared-doc")], "m1", 1,
    )
    second = _message(
        [_context("cou-2", "shared-doc")],
        [], "m2", 2,
    )

    result = analyze_v4_lifecycle([first, second])

    assert result.document_reuse["shared-doc"] == ("m1:cou-1", "m2:cou-2")
    relationships = analyze_v4_relationships([first, second])
    assert "ICH4-COU-007" not in {finding.rule_id for finding in relationships.findings}


def test_field_mapping_file_pins_ich_cou_oid_and_cv_release():
    root = Path(__file__).parents[1]
    mappings = load_v4_vocabulary_field_mappings(
        root / "profiles" / "ectd_v4_0_vocabulary_field_mappings.yaml"
    )

    assert len(mappings) == 2
    assert mappings[0].code_system == ICH_COU_OID
    assert mappings[0].version == "6"
    assert mappings[0].vocabulary_id == "ich-context-of-use"
    assert mappings[1].mapping_id == "ICH4-KWD-TYPE"
    assert mappings[1].version == "4"


def test_vocabulary_field_mapping_validates_exact_release(tmp_path: Path):
    source = tmp_path / "message.xml"
    source.write_text(_xml_message(), encoding="utf-8")
    registry = V4VocabularyRegistry([
        Vocabulary("ICH-COU", "7.0", frozenset({"ich_2.5"})),
        Vocabulary("ICH-COU", "6.0", frozenset({"old_code"})),
    ])
    mapping = V4VocabularyFieldMapping(
        mapping_id="ICH4-COU-CODE",
        field_name="Context of Use code",
        xpath="//*[local-name()='contextOfUse']/*[local-name()='code']",
        vocabulary_id="ICH-COU",
        version="7.0",
        code_system=ICH_COU_OID,
    )

    findings = validate_v4_message_vocabularies(source, registry, [mapping])

    assert findings == ()


def test_vocabulary_field_mapping_does_not_fall_back_to_another_release(tmp_path: Path):
    source = tmp_path / "message.xml"
    source.write_text(_xml_message(code="old_code"), encoding="utf-8")
    registry = V4VocabularyRegistry([
        Vocabulary("ICH-COU", "6.0", frozenset({"old_code"})),
        Vocabulary("ICH-COU", "7.0", frozenset({"ich_2.5"})),
    ])
    mapping = V4VocabularyFieldMapping(
        "ICH4-COU-CODE", "Context of Use code",
        "//*[local-name()='contextOfUse']/*[local-name()='code']",
        "ICH-COU", "7.0", ICH_COU_OID,
    )

    findings = validate_v4_message_vocabularies(source, registry, [mapping])

    assert len(findings) == 1
    assert "not present" in findings[0].message


def test_v4_lifecycle_supports_one_to_many_replacement_in_one_submission_unit():
    first = _message(
        [_context("cou-old", "doc-old")],
        [V4DocumentReference("doc-old")], "m1", 1,
    )
    second = _message(
        [
            _context("cou-new-a", "doc-a", related=("cou-old",)),
            _context("cou-new-b", "doc-b", related=("cou-old",)),
        ],
        [V4DocumentReference("doc-a"), V4DocumentReference("doc-b")],
        "m2", 2,
    )

    result = analyze_v4_lifecycle([first, second])

    assert result.final_context_status == {
        "cou-old": "obsolete",
        "cou-new-a": "active",
        "cou-new-b": "active",
    }
    assert not result.findings


def test_v4_lifecycle_supports_many_to_one_replacement():
    first = _message(
        [_context("cou-old-a", "doc-a"), _context("cou-old-b", "doc-b")],
        [V4DocumentReference("doc-a"), V4DocumentReference("doc-b")],
        "m1", 1,
    )
    second = _message(
        [_context("cou-new", "doc-new", related=("cou-old-a", "cou-old-b"))],
        [V4DocumentReference("doc-new")],
        "m2", 2,
    )

    result = analyze_v4_lifecycle([first, second])

    assert result.final_context_status == {
        "cou-old-a": "obsolete",
        "cou-old-b": "obsolete",
        "cou-new": "active",
    }
    assert not result.findings


def test_v4_regression_runner_checks_schema_and_relationship_expectations(tmp_path: Path):
    import yaml

    from open_ectd_validator.v4.regression import run_v4_regression_suite

    package_root = tmp_path / "official-package"
    core = package_root / "coreschemas"
    schema_dir = package_root / "schema"
    core.mkdir(parents=True)
    schema_dir.mkdir()
    schema_file = schema_dir / "message.xsd"
    schema_file.write_text(
        """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
          targetNamespace="urn:hl7-org:v3" xmlns="urn:hl7-org:v3"
          elementFormDefault="qualified">
          <xs:element name="PORP_IN000001UV">
            <xs:complexType><xs:sequence>
              <xs:any minOccurs="0" maxOccurs="unbounded"
                namespace="##any" processContents="lax"/>
            </xs:sequence></xs:complexType>
          </xs:element>
        </xs:schema>""",
        encoding="utf-8",
    )
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "valid.xml").write_text(_xml_message(), encoding="utf-8")
    (fixtures / "dangling.xml").write_text(
        _xml_message(include_document=False), encoding="utf-8"
    )
    (fixtures / "schema-invalid.xml").write_text(
        '<Wrong xmlns="urn:hl7-org:v3"/>', encoding="utf-8"
    )
    manifest = fixtures / "manifest.yaml"
    manifest.write_text(yaml.safe_dump({
        "implementation_guide_version": "1.7",
        "fixtures": [
            {"id": "valid", "path": "valid.xml", "expected_schema_valid": True,
             "expected_relationship_rule_ids": []},
            {"id": "dangling-document", "path": "dangling.xml",
             "expected_schema_valid": True,
             "expected_relationship_rule_ids": ["ICH4-COU-007"]},
            {"id": "invalid-schema", "path": "schema-invalid.xml",
             "expected_schema_valid": False,
             "expected_relationship_rule_ids": []},
        ],
    }), encoding="utf-8")

    result = run_v4_regression_suite(
        manifest, schema_file, package_root,
        selected_implementation_guide_version="1.7",
    )

    assert result.passed
    assert result.passed_count == 3
    assert result.failed_count == 0
    assert len(result.schema_package_sha256) == 64
    negative = next(case for case in result.cases if case.fixture_id == "invalid-schema")
    assert negative.schema_diagnostics


def test_v4_regression_runner_rejects_implementation_guide_release_mismatch(tmp_path: Path):
    import yaml
    import pytest

    from open_ectd_validator.v4.regression import run_v4_regression_suite

    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(yaml.safe_dump({
        "implementation_guide_version": "1.7",
        "fixtures": [{"id": "one", "path": "one.xml", "expected_schema_valid": True}],
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="release mismatch"):
        run_v4_regression_suite(
            manifest, tmp_path / "message.xsd", tmp_path,
            selected_implementation_guide_version="1.6",
        )


def test_v4_forward_compatibility_leaf_reference_is_reported_not_misparsed_as_unknown():
    legacy_id = (
        "2.16.840.1.113883.3.989.2.2.1.13.1#0000.ich#LEAF123"
    )
    first = _message(
        [_context("cou-v4", "doc-v4", related=(legacy_id,))],
        [V4DocumentReference("doc-v4")], "m-v4", 1,
    )

    result = analyze_v4_lifecycle([first])

    assert result.final_context_status["cou-v4"] == "active"
    assert "ICH4-LC-010" in {finding.rule_id for finding in result.findings}
    assert "ICH4-LC-005" not in {finding.rule_id for finding in result.findings}


def test_v4_relationship_checker_does_not_require_legacy_leaf_document_entity():
    legacy_document_id = (
        "2.16.840.1.113883.3.989.2.2.1.13.1#0000.ich#LEAF123"
    )
    context = _context("cou-v4", legacy_document_id)
    message = _message([context])

    result = analyze_v4_relationships([message])

    assert "ICH4-COU-007" not in {finding.rule_id for finding in result.findings}


def test_v4_lifecycle_rejects_related_reference_to_previously_suspended_context():
    first = _message(
        [_context("cou-1", "doc-1")],
        [V4DocumentReference("doc-1")], "m1", 1,
    )
    suspended = _message(
        [_context("cou-1", None, status="suspended")], message_id="m2", sequence=2
    )
    resubmitted = _message(
        [_context("cou-2", "doc-2", related=("cou-1",))],
        [V4DocumentReference("doc-2")], "m3", 3,
    )

    result = analyze_v4_lifecycle([first, suspended, resubmitted])

    assert result.final_context_status == {"cou-1": "suspended"}
    assert "ICH4-LC-006" in {finding.rule_id for finding in result.findings}


def test_validate_and_parse_requires_matching_ich_implementation_guide_release(tmp_path: Path):
    import pytest

    from open_ectd_validator.v4.message_parser import validate_and_parse_v4_message

    package_root = tmp_path / "package"
    (package_root / "coreschemas").mkdir(parents=True)
    schema_dir = package_root / "schema"
    schema_dir.mkdir()
    schema_file = schema_dir / "message.xsd"
    schema_file.write_text(
        """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
          targetNamespace="urn:hl7-org:v3" xmlns="urn:hl7-org:v3"
          elementFormDefault="qualified">
          <xs:element name="PORP_IN000001UV">
            <xs:complexType><xs:sequence>
              <xs:any minOccurs="0" maxOccurs="unbounded"
                namespace="##any" processContents="lax"/>
            </xs:sequence></xs:complexType>
          </xs:element>
        </xs:schema>""",
        encoding="utf-8",
    )
    message_file = tmp_path / "submissionunit.xml"
    message_file.write_text(_xml_message(), encoding="utf-8")

    message = validate_and_parse_v4_message(
        message_file, schema_file, package_root,
        implementation_guide_version="1.7",
        required_implementation_guide_version="1.7",
    )
    assert message.implementation_guide_version == "1.7"

    with pytest.raises(ValueError, match="does not match"):
        validate_and_parse_v4_message(
            message_file, schema_file, package_root,
            implementation_guide_version="1.6",
            required_implementation_guide_version="1.7",
        )


def test_v4_history_rules_accept_valid_sequence_and_context_group_replacement():
    from open_ectd_validator.v4.lifecycle import validate_v4_history_rules

    first = _message(
        [_context("cou-old", "doc-old", code="ich_2.5", keywords={"ICH|kind": "kind"})],
        [V4DocumentReference("doc-old")], "m1", 1,
    )
    replacement = _message(
        [_context("cou-new", "doc-new", code="ich_2.5", related=("cou-old",),
                  keywords={"ICH|kind": "kind"})],
        [V4DocumentReference("doc-new")], "m2", 2,
    )
    assert validate_v4_history_rules([first, replacement]) == ()


def test_v4_history_rules_detect_context_group_mismatch_and_unknown_related_context():
    from open_ectd_validator.v4.lifecycle import validate_v4_history_rules

    first = _message(
        [_context("cou-old", "doc-old", code="ich_2.5")],
        [V4DocumentReference("doc-old")], "m1", 1,
    )
    mismatch = _message(
        [_context("cou-new", "doc-new", code="ich_2.4", related=("cou-old",))],
        [V4DocumentReference("doc-new")], "m2", 2,
    )
    unresolved = _message(
        [_context("cou-third", "doc-third", related=("not-submitted",))],
        [V4DocumentReference("doc-third")], "m3", 3,
    )

    findings = validate_v4_history_rules([first, mismatch, unresolved])
    rule_ids = {finding.rule_id for finding in findings}
    assert "eCTD4-025" in rule_ids
    assert "eCTD4-026" in rule_ids


def test_v4_history_rules_check_initial_and_unique_sequence_numbers():
    from open_ectd_validator.v4.lifecycle import validate_v4_history_rules

    first = _message([_context("cou-1", "doc-1")], [V4DocumentReference("doc-1")], "m1", 2)
    duplicate = _message([_context("cou-2", "doc-2")], [V4DocumentReference("doc-2")], "m2", 2)
    rule_ids = {finding.rule_id for finding in validate_v4_history_rules([first, duplicate])}
    assert "eCTD4-014" in rule_ids
    assert "eCTD4-015" in rule_ids


def test_v4_history_rules_require_suspended_context_to_exist_and_be_active():
    from open_ectd_validator.v4.lifecycle import validate_v4_history_rules

    unknown_suspension = _message(
        [_context("never-seen", None, status="suspended")], message_id="m1", sequence=1
    )
    findings = validate_v4_history_rules([unknown_suspension])
    assert "eCTD4-080" in {finding.rule_id for finding in findings}


def test_v4_regression_runner_executes_multi_sequence_history_fixtures(tmp_path: Path):
    import yaml

    from open_ectd_validator.v4.regression import run_v4_regression_suite

    package_root = tmp_path / "ich-package"
    (package_root / "coreschemas").mkdir(parents=True)
    schema_dir = package_root / "schema"
    schema_dir.mkdir()
    schema_file = schema_dir / "message.xsd"
    schema_file.write_text(
        """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
          targetNamespace="urn:hl7-org:v3" xmlns="urn:hl7-org:v3"
          elementFormDefault="qualified">
          <xs:element name="PORP_IN000001UV">
            <xs:complexType><xs:sequence>
              <xs:any minOccurs="0" maxOccurs="unbounded"
                namespace="##any" processContents="lax"/>
            </xs:sequence></xs:complexType>
          </xs:element>
        </xs:schema>""",
        encoding="utf-8",
    )
    fixtures = tmp_path / "history-fixtures"
    fixtures.mkdir()
    (fixtures / "seq1.xml").write_text(
        _xml_message(context_id="cou-old", document_id="doc-old"), encoding="utf-8"
    )
    (fixtures / "seq2-valid.xml").write_text(
        _xml_message(context_id="cou-new", document_id="doc-new",
                     related_id="cou-old", sequence=2), encoding="utf-8"
    )
    (fixtures / "seq2-wrong-group.xml").write_text(
        _xml_message(context_id="cou-new", document_id="doc-new",
                     related_id="cou-old", code="ich_2.4", sequence=2), encoding="utf-8"
    )
    manifest = fixtures / "manifest.yaml"
    manifest.write_text(yaml.safe_dump({
        "implementation_guide_version": "1.7",
        "fixtures": [
            {"id": "valid-sequence-one", "path": "seq1.xml",
             "expected_schema_valid": True, "expected_relationship_rule_ids": []},
        ],
        "histories": [
            {"id": "valid-context-group-replacement",
             "messages": ["seq1.xml", "seq2-valid.xml"],
             "expected_history_rule_ids": []},
            {"id": "context-group-mismatch",
             "messages": ["seq1.xml", "seq2-wrong-group.xml"],
             "expected_history_rule_ids": ["eCTD4-025"]},
        ],
    }), encoding="utf-8")

    result = run_v4_regression_suite(
        manifest, schema_file, package_root,
        selected_implementation_guide_version="1.7",
    )

    assert result.passed
    assert result.passed_count == 3
    assert result.failed_count == 0
    assert len(result.history_cases) == 2


def test_v4_history_rules_report_unresolved_document_reference_as_rule_076():
    from open_ectd_validator.v4.lifecycle import validate_v4_history_rules

    message = _message(
        [_context("cou-1", "missing-document")],
        [], "m1", 1,
    )
    findings = validate_v4_history_rules([message])
    assert "eCTD4-076" in {finding.rule_id for finding in findings}


def test_parser_maps_keyword_definition_and_display_name(tmp_path: Path):
    source = tmp_path / "keyword-definition.xml"
    source.write_text(
        _xml_message(keyword_display_name="Study001_$Study Title"),
        encoding="utf-8",
    )
    message = parse_v4_message(source)

    assert len(message.keyword_definitions) == 1
    definition = message.keyword_definitions[0]
    assert definition.code == "ich_keyword_type_8"
    assert definition.code_system == "2.16.840.1.113883.3.989.2.2.1.5.2"
    assert definition.values[0].code == "study-1"
    assert definition.values[0].display_name == "Study001_$Study Title"


def test_v4_history_rules_enforce_keyword_definition_display_name_stability():
    from open_ectd_validator.v4.lifecycle import validate_v4_history_rules

    first_xml = _xml_message(
        context_id="cou-1", document_id="doc-1",
        keyword_display_name="Study001_$Study Title", sequence=1,
    )
    second_xml = _xml_message(
        context_id="cou-2", document_id="doc-2",
        keyword_display_name="Study001_$Changed Title", sequence=2,
    )
    # Parse through the same XML adapter used by the desktop workflow.
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        first_path = Path(directory) / "seq1.xml"
        second_path = Path(directory) / "seq2.xml"
        first_path.write_text(first_xml, encoding="utf-8")
        second_path.write_text(second_xml, encoding="utf-8")
        messages = [parse_v4_message(first_path), parse_v4_message(second_path)]

    assert "eCTD4-068" in {
        finding.rule_id for finding in validate_v4_history_rules(messages)
    }
