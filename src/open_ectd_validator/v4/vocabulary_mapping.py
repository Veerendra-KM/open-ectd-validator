"""Explicit field-to-Genericode mappings for ICH eCTD v4.0 messages."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import yaml
from lxml import etree

from .controlled_vocabulary import V4VocabularyRegistry
from .models import V4Message


@dataclass(frozen=True, slots=True)
class V4VocabularyFieldMapping:
    mapping_id: str
    field_name: str
    xpath: str
    vocabulary_id: str
    version: str
    code_system: str
    code_attribute: str = "code"
    code_system_attribute: str = "codeSystem"


@dataclass(frozen=True, slots=True)
class V4VocabularyValidationFinding:
    mapping_id: str
    field_name: str
    code: str
    code_system: str
    vocabulary_id: str
    version: str
    message: str


def load_v4_vocabulary_field_mappings(path: str | Path) -> tuple[V4VocabularyFieldMapping, ...]:
    """Load explicit XPath/OID/release mappings; no OID or release is inferred."""
    source = Path(path)
    try:
        data = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"Could not load v4.0 vocabulary field mappings: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("mappings"), list):
        raise ValueError("Vocabulary mapping file must contain a mappings list.")
    mappings: list[V4VocabularyFieldMapping] = []
    seen: set[str] = set()
    for item in data["mappings"]:
        if not isinstance(item, dict):
            raise ValueError("Each vocabulary field mapping must be an object.")
        required = ("mapping_id", "field_name", "xpath", "vocabulary_id", "version", "code_system")
        if any(not str(item.get(key, "")).strip() for key in required):
            raise ValueError(f"Mapping requires: {', '.join(required)}.")
        mapping_id = str(item["mapping_id"]).strip()
        if mapping_id in seen:
            raise ValueError(f"Duplicate vocabulary mapping ID: {mapping_id}")
        seen.add(mapping_id)
        mappings.append(V4VocabularyFieldMapping(
            mapping_id=mapping_id,
            field_name=str(item["field_name"]).strip(),
            xpath=str(item["xpath"]).strip(),
            vocabulary_id=str(item["vocabulary_id"]).strip(),
            version=str(item["version"]).strip(),
            code_system=str(item["code_system"]).strip(),
            code_attribute=str(item.get("code_attribute", "code")),
            code_system_attribute=str(item.get("code_system_attribute", "codeSystem")),
        ))
    return tuple(mappings)


def validate_v4_message_vocabularies(
    xml_file: str | Path,
    registry: V4VocabularyRegistry,
    mappings: Iterable[V4VocabularyFieldMapping],
) -> tuple[V4VocabularyValidationFinding, ...]:
    """Validate only fields explicitly mapped to an exact vocabulary release."""
    path = Path(xml_file).resolve()
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False,
    )
    try:
        root = etree.parse(str(path), parser).getroot()
    except (OSError, etree.XMLSyntaxError) as exc:
        raise ValueError(f"Could not parse v4.0 message for vocabulary validation: {exc}") from exc

    findings: list[V4VocabularyValidationFinding] = []
    for mapping in mappings:
        try:
            nodes = root.xpath(mapping.xpath)
        except etree.XPathError as exc:
            raise ValueError(f"Invalid XPath for mapping {mapping.mapping_id}: {exc}") from exc
        for node in nodes:
            if not isinstance(node, etree._Element):
                continue
            code = (node.get(mapping.code_attribute) or "").strip()
            code_system = (node.get(mapping.code_system_attribute) or "").strip()
            if not code:
                findings.append(V4VocabularyValidationFinding(
                    mapping.mapping_id, mapping.field_name, "", code_system,
                    mapping.vocabulary_id, mapping.version,
                    "Mapped coded field has no code attribute.",
                ))
                continue
            if code_system != mapping.code_system:
                findings.append(V4VocabularyValidationFinding(
                    mapping.mapping_id, mapping.field_name, code, code_system,
                    mapping.vocabulary_id, mapping.version,
                    "Message codeSystem does not match the explicitly mapped OID.",
                ))
                continue
            result = registry.validate(
                mapping.vocabulary_id, code, version=mapping.version
            )
            if result is not None:
                findings.append(V4VocabularyValidationFinding(
                    mapping.mapping_id, mapping.field_name, code, code_system,
                    mapping.vocabulary_id, mapping.version, result.message,
                ))
    return tuple(findings)
