"""Versioned eCTD v4.0 controlled-vocabulary registry and Genericode importer.

Vocabulary identity, version and selected code/label columns are explicit inputs.
The importer does not infer regulatory meaning from filenames or v3 vocabularies.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping

from lxml import etree


@dataclass(frozen=True, slots=True)
class Vocabulary:
    vocabulary_id: str
    version: str
    codes: frozenset[str]
    labels: Mapping[str, str] = field(default_factory=dict)
    source_file: str | None = None
    source_sha256: str | None = None
    code_system_oid: str | None = None
    statuses: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VocabularyFinding:
    vocabulary_id: str
    code: str
    message: str
    version: str | None = None


def _safe_xml_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False,
    )


def import_genericode(
    source_file: str | Path,
    vocabulary_id: str,
    version: str,
    code_column_id: str,
    label_column_id: str | None = None,
) -> Vocabulary:
    """Import one OASIS Genericode CodeList using explicit column mappings."""
    path = Path(source_file).resolve()
    if not path.is_file() or path.suffix.lower() not in {".xml", ".gc"}:
        raise ValueError("Select a local Genericode XML or .gc file.")
    if not vocabulary_id.strip() or not version.strip() or not code_column_id.strip():
        raise ValueError("Vocabulary ID, version and code column ID are required.")
    try:
        root = etree.parse(str(path), _safe_xml_parser()).getroot()
    except (OSError, etree.XMLSyntaxError) as exc:
        raise ValueError(f"Could not parse local Genericode file: {exc}") from exc
    if etree.QName(root).localname != "CodeList":
        raise ValueError("The selected XML root is not a Genericode CodeList.")

    codes: set[str] = set()
    labels: dict[str, str] = {}
    statuses: dict[str, str] = {}
    rows = root.xpath(".//*[local-name()='SimpleCodeList']/*[local-name()='Row']")
    if not rows:
        rows = root.xpath(".//*[local-name()='Row']")
    if not rows:
        raise ValueError("No Genericode Row elements were found.")

    for row in rows:
        values: dict[str, str] = {}
        for value in row.xpath("./*[local-name()='Value']"):
            column_ref = value.get("ColumnRef")
            if not column_ref:
                refs = value.xpath("./*[local-name()='ColumnRef']/@Ref")
                column_ref = str(refs[0]) if refs else None
            texts = value.xpath("./*[local-name()='SimpleValue']/text()")
            if column_ref and texts:
                values[str(column_ref)] = str(texts[0]).strip()
        code = values.get(code_column_id, "")
        if not code:
            continue
        if code in codes:
            raise ValueError(f"Duplicate code '{code}' in Genericode source.")
        codes.add(code)
        if label_column_id and values.get(label_column_id):
            labels[code] = values[label_column_id]
        if values.get("status"):
            statuses[code] = values["status"]

    if not codes:
        raise ValueError(
            f"No codes found for the explicitly selected column '{code_column_id}'."
        )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return Vocabulary(
        vocabulary_id=vocabulary_id.strip(),
        version=version.strip(),
        codes=frozenset(codes),
        labels=labels,
        source_file=path.name,
        source_sha256=digest,
        statuses=statuses,
    )


class V4VocabularyRegistry:
    """Versioned registry; validation never silently selects a different release."""

    def __init__(self, vocabularies: Iterable[Vocabulary] = ()) -> None:
        self._items: dict[tuple[str, str], Vocabulary] = {}
        for vocabulary in vocabularies:
            self.register(vocabulary)

    def register(self, vocabulary: Vocabulary) -> None:
        if not vocabulary.vocabulary_id.strip() or not vocabulary.version.strip():
            raise ValueError("Vocabulary ID and version are required.")
        if not vocabulary.codes:
            raise ValueError("A vocabulary must contain at least one code.")
        key = (vocabulary.vocabulary_id, vocabulary.version)
        if key in self._items:
            raise ValueError(
                f"Vocabulary {vocabulary.vocabulary_id} version "
                f"{vocabulary.version} is already registered."
            )
        self._items[key] = vocabulary

    def get(self, vocabulary_id: str, version: str) -> Vocabulary | None:
        return self._items.get((vocabulary_id, version))

    def validate(
        self, vocabulary_id: str, code: str, version: str | None = None
    ) -> VocabularyFinding | None:
        if version is None:
            matches = [
                item for (item_id, _), item in self._items.items()
                if item_id == vocabulary_id
            ]
            if len(matches) > 1:
                return VocabularyFinding(
                    vocabulary_id, code,
                    "Multiple versions are loaded; specify the required version.",
                )
            vocabulary = matches[0] if matches else None
        else:
            vocabulary = self.get(vocabulary_id, version)
        if vocabulary is None:
            return VocabularyFinding(
                vocabulary_id, code,
                "Requested vocabulary/version is not loaded; validation was not performed.",
                version,
            )
        if code not in vocabulary.codes:
            return VocabularyFinding(
                vocabulary_id, code,
                f"Code is not present in loaded vocabulary version {vocabulary.version}.",
                vocabulary.version,
            )
        status = vocabulary.statuses.get(code, "").strip().lower()
        if status and status != "active":
            return VocabularyFinding(
                vocabulary_id, code,
                f"Code is present but its status is '{vocabulary.statuses[code]}' in vocabulary version {vocabulary.version}.",
                vocabulary.version,
            )
        return None

    def versions(self) -> Mapping[str, str]:
        result: dict[str, str] = {}
        for (vocabulary_id, version) in sorted(self._items):
            key = vocabulary_id if vocabulary_id not in result else f"{vocabulary_id}@{version}"
            result[key] = version
        return result

    def entries(self) -> tuple[Vocabulary, ...]:
        return tuple(self._items[key] for key in sorted(self._items))
