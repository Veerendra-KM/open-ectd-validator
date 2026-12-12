"""Version 4.0 message-domain models, independent of v3.2.2 index files."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class V4Identifier:
    """HL7 identifier value; root is the namespace and extension is optional."""

    root: str
    extension: str | None = None

    @property
    def key(self) -> str:
        return f"{self.root}#{self.extension}" if self.extension else self.root


@dataclass(frozen=True, slots=True)
class V4DocumentReference:
    """A v4.0 Document entity, referenced by one or more Contexts of Use."""

    document_id: str
    file_path: Path | None = None
    checksum: str | None = None
    checksum_algorithm: str | None = None
    identifier: V4Identifier | None = None
    title: str | None = None
    media_type: str | None = None
    language: str | None = None
    source_submission_unit: str | None = None


@dataclass(frozen=True, slots=True)
class V4ContextOfUse:
    """A v4.0 Context of Use and its document/lifecycle relationships."""

    context_of_use_id: str
    document_reference_id: str | None
    code: str | None = None
    code_system: str | None = None
    keywords: Mapping[str, str] = field(default_factory=dict)
    status_code: str = "active"
    priority_number: str | None = None
    related_context_of_use_ids: tuple[str, ...] = ()
    identifier: V4Identifier | None = None


@dataclass(frozen=True, slots=True)
class V4KeywordValue:
    """A coded value and display name in an RPS Keyword Definition."""

    code: str | None = None
    code_system: str | None = None
    display_name: str | None = None


@dataclass(frozen=True, slots=True)
class V4KeywordDefinition:
    """Application-scoped keyword definition with its coded value items."""

    code: str | None = None
    code_system: str | None = None
    status_code: str | None = None
    values: tuple[V4KeywordValue, ...] = ()


@dataclass(frozen=True, slots=True)
class V4SubmissionUnit:
    """Normalized submission-unit data extracted from a v4.0 XML message."""

    submission_unit_id: str
    submission_unit_type: str | None = None
    sequence_number: int | None = None
    context_of_use: tuple[V4ContextOfUse, ...] = ()
    document_references: tuple[V4DocumentReference, ...] = ()
    submission_unit_type_code_system: str | None = None


@dataclass(frozen=True, slots=True)
class V4Message:
    """Normalized eCTD v4.0 message envelope.

    Parsing is performed by a v4-specific adapter. No v3.2.2 index.xml,
    leaf-operation, or New/Replace/Append/Delete assumptions are represented.
    """

    message_id: str
    application_id: str
    submission_unit: V4SubmissionUnit
    source_xml: Path | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
    implementation_guide_version: str | None = None
    keyword_definitions: tuple[V4KeywordDefinition, ...] = ()
