from pathlib import Path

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
