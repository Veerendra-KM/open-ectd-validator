from pathlib import Path
import os

import pytest
from lxml import etree

from open_ectd_validator.v4.controlled_vocabulary import V4VocabularyRegistry, Vocabulary
from open_ectd_validator.v4.models import V4ContextOfUse, V4DocumentReference, V4Message, V4SubmissionUnit
from open_ectd_validator.v4.registry import V4Rule, V4RuleRegistry
from open_ectd_validator.v4.schema import inspect_schema_package, load_v4_schema, validate_v4_message


def test_v4_message_model_uses_context_of_use_and_document_references() -> None:
    document = V4DocumentReference(document_id="doc-1", file_path=Path("m1/cover.pdf"))
    context = V4ContextOfUse(
        context_of_use_id="cou-1",
        document_reference_id="doc-1",
        code="cover-letter",
        code_system="example-system",
    )
    message = V4Message(
        message_id="message-1",
        application_id="application-1",
        submission_unit=V4SubmissionUnit(
            submission_unit_id="unit-1",
            sequence_number=1,
            context_of_use=(context,),
            document_references=(document,),
        ),
    )
    assert message.submission_unit.context_of_use[0].document_reference_id == "doc-1"
    assert message.submission_unit.document_references[0].document_id == "doc-1"


def test_v4_schema_package_requires_both_ich_directories(tmp_path: Path) -> None:
    (tmp_path / "coreschemas").mkdir()
    with pytest.raises(ValueError, match="schema"):
        inspect_schema_package(tmp_path)
    (tmp_path / "schema").mkdir()
    (tmp_path / "schema" / "placeholder.xsd").write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>',
        encoding="utf-8",
    )
    package = inspect_schema_package(tmp_path)
    assert package.core_schemas.name == "coreschemas"
    assert package.schemas.name == "schema"


def test_v4_schema_loader_validates_local_xml(tmp_path: Path) -> None:
    xsd = tmp_path / "message.xsd"
    xml = tmp_path / "message.xml"
    xsd.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:element name="message" type="xs:string"/>'
        '</xs:schema>',
        encoding="utf-8",
    )
    xml.write_text("<message>valid</message>", encoding="utf-8")
    schema = load_v4_schema(xsd)
    assert validate_v4_message(xml, schema) == []
    xml.write_text("<message><nested/></message>", encoding="utf-8")
    assert validate_v4_message(xml, schema)


def test_v4_vocabulary_registry_requires_explicit_versioned_codes() -> None:
    registry = V4VocabularyRegistry([Vocabulary("submission-type", "7.0", frozenset({"original", "response"}))])
    assert registry.validate("submission-type", "original") is None
    assert registry.validate("submission-type", "unknown") is not None
    assert registry.validate("missing-vocabulary", "x") is not None
    assert registry.versions() == {"submission-type": "7.0"}


def test_v4_rule_registry_keeps_authority_tracks_separate() -> None:
    registry = V4RuleRegistry([
        V4Rule("EU4-001", "EMA", "EU", "4.0", "EU rule"),
        V4Rule("FDA4-001", "FDA", "US", "4.0", "FDA rule"),
    ])
    assert [rule.rule_id for rule in registry.get_rules("EMA", "EU", "4.0")] == ["EU4-001"]
    assert [rule.rule_id for rule in registry.get_rules("FDA", "US", "4.0")] == ["FDA4-001"]
    assert registry.get_rules("EMA", "EU", "3.2.2") == ()


def test_v4_schema_package_discovers_real_xsd_inventory_and_validates_include(tmp_path: Path) -> None:
    core = tmp_path / "coreschemas"
    schema_dir = tmp_path / "schema"
    core.mkdir()
    schema_dir.mkdir()
    (core / "types.xsd").write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:simpleType name="MessageText"><xs:restriction base="xs:string">'
        '<xs:minLength value="1"/></xs:restriction></xs:simpleType></xs:schema>',
        encoding="utf-8",
    )
    entry = schema_dir / "message.xsd"
    entry.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:include schemaLocation="../coreschemas/types.xsd"/>'
        '<xs:element name="message" type="MessageText"/></xs:schema>',
        encoding="utf-8",
    )
    xml = tmp_path / "message.xml"
    xml.write_text("<message>valid</message>", encoding="utf-8")

    package = inspect_schema_package(tmp_path)
    assert len(package.xsd_files) == 2
    schema = load_v4_schema(entry, package_root=package.root)
    assert validate_v4_message(xml, schema) == []


def test_v4_schema_package_rejects_dependency_escape(tmp_path: Path) -> None:
    core = tmp_path / "coreschemas"
    schema_dir = tmp_path / "schema"
    core.mkdir()
    schema_dir.mkdir()
    outside = tmp_path.parent / "outside-v4-types.xsd"
    outside.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>',
        encoding="utf-8",
    )
    entry = schema_dir / "message.xsd"
    entry.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        f'<xs:include schemaLocation="{outside.as_posix()}"/>'
        '</xs:schema>',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="outside|Absolute|prohibited|escapes"):
        load_v4_schema(entry, package_root=tmp_path)


def test_v4_schema_package_rejects_network_schema_dependency(tmp_path: Path) -> None:
    core = tmp_path / "coreschemas"
    schema_dir = tmp_path / "schema"
    core.mkdir()
    schema_dir.mkdir()
    entry = schema_dir / "message.xsd"
    entry.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:include schemaLocation="https://example.invalid/types.xsd"/>'
        '</xs:schema>',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Network|prohibited|Could not load"):
        load_v4_schema(entry, package_root=tmp_path)


def test_genericode_import_preserves_version_codes_labels_and_fingerprint(tmp_path: Path) -> None:
    from open_ectd_validator.v4.controlled_vocabulary import import_genericode

    source = tmp_path / "submission-type.gc"
    source.write_text(
        '''<CodeList xmlns="http://docs.oasis-open.org/codelist/ns/genericode/1.0/">
          <Identification><ShortName>Submission Type</ShortName></Identification>
          <SimpleCodeList>
            <Row><Value ColumnRef="code"><SimpleValue>original</SimpleValue></Value>
              <Value ColumnRef="label"><SimpleValue>Original Submission</SimpleValue></Value></Row>
            <Row><Value ColumnRef="code"><SimpleValue>response</SimpleValue></Value>
              <Value ColumnRef="label"><SimpleValue>Response</SimpleValue></Value></Row>
          </SimpleCodeList>
        </CodeList>''',
        encoding="utf-8",
    )
    vocabulary = import_genericode(
        source, vocabulary_id="submission-type", version="7.0",
        code_column_id="code", label_column_id="label",
    )

    assert vocabulary.codes == frozenset({"original", "response"})
    assert vocabulary.labels["original"] == "Original Submission"
    assert vocabulary.source_file == source.name
    assert len(vocabulary.source_sha256 or "") == 64


def test_genericode_import_requires_explicit_column_mapping_and_rejects_duplicates(tmp_path: Path) -> None:
    from open_ectd_validator.v4.controlled_vocabulary import import_genericode

    source = tmp_path / "duplicate.gc"
    source.write_text(
        '''<CodeList><SimpleCodeList>
          <Row><Value ColumnRef="code"><SimpleValue>A</SimpleValue></Value></Row>
          <Row><Value ColumnRef="code"><SimpleValue>A</SimpleValue></Value></Row>
        </SimpleCodeList></CodeList>''',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Duplicate code"):
        import_genericode(source, "example", "1.0", "code")


def test_v4_vocabulary_registry_keeps_multiple_versions_without_fallback() -> None:
    registry = V4VocabularyRegistry([
        Vocabulary("submission-type", "7.0", frozenset({"original"})),
        Vocabulary("submission-type", "6.0", frozenset({"legacy"})),
    ])
    assert registry.validate("submission-type", "original", version="7.0") is None
    assert registry.validate("submission-type", "legacy", version="6.0") is None
    assert registry.validate("submission-type", "legacy", version="7.0") is not None
    assert "Multiple versions" in registry.validate("submission-type", "original").message


def test_v4_schema_package_accepts_ich_v17_multicacheschemas_layout(tmp_path: Path) -> None:
    core = tmp_path / "coreschemas"
    multicache = tmp_path / "multicacheschemas"
    core.mkdir()
    multicache.mkdir()
    (core / "types.xsd").write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>',
        encoding="utf-8",
    )
    entry = multicache / "PORP_IN000001UV.xsd"
    entry.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"/>',
        encoding="utf-8",
    )
    package = inspect_schema_package(tmp_path)
    assert package.schemas.name == "multicacheschemas"
    assert len(package.xsd_files) == 2
    load_v4_schema(entry, package_root=package.root)


def test_official_ich_v17_schema_package_valid_and_invalid_messages_when_configured() -> None:
    """Set OPEN_ECTD_ICH_V4_SCHEMA_ROOT to an extracted official ICH v1.7 schema folder."""
    package_root_value = os.environ.get("OPEN_ECTD_ICH_V4_SCHEMA_ROOT")
    if not package_root_value:
        pytest.skip("Official ICH v1.7 package not mounted in this CI environment.")
    package = inspect_schema_package(package_root_value)
    entry = package.schemas / "PORP_IN000001UV.xsd"
    assert entry.is_file()
    schema = load_v4_schema(entry, package_root=package.root)
    fixture_root = Path(__file__).parent / "fixtures" / "v4_0"
    valid = fixture_root / "ich_v17_valid_message.xml"
    invalid = fixture_root / "ich_v17_invalid_message.xml"
    assert validate_v4_message(valid, schema) == []
    assert validate_v4_message(invalid, schema)
