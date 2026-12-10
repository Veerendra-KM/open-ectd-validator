"""Version 4.0 message-domain models, independent of v3.2.2 index files."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class V4DocumentReference:
    """A v4.0 document reference identified by its v4 message-level ID."""

    document_id: str
    file_path: Path | None = None
    checksum: str | None = None
    checksum_algorithm: str | None = None


@dataclass(frozen=True, slots=True)
class V4ContextOfUse:
    """A v4.0 context of use and its document relationship."""

    context_of_use_id: str
    document_reference_id: str
    code: str | None = None
    code_system: str | None = None
    keywords: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class V4SubmissionUnit:
    """Normalized submission-unit data extracted by a schema-aware adapter."""

    submission_unit_id: str
    submission_unit_type: str | None = None
    sequence_number: int | None = None
    context_of_use: tuple[V4ContextOfUse, ...] = ()
    document_references: tuple[V4DocumentReference, ...] = ()


@dataclass(frozen=True, slots=True)
class V4Message:
    """Normalized eCTD v4.0 message envelope.

    XML parsing is intentionally delegated to a schema/version-specific
    adapter. This avoids guessing namespace or XPath semantics and prevents
    v3.2.2 index.xml assumptions from leaking into the v4.0 model.
    """

    message_id: str
    application_id: str
    submission_unit: V4SubmissionUnit
    source_xml: Path | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
