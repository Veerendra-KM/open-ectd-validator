"""Shared data models for validation results."""

from dataclasses import asdict, dataclass
from typing import Literal

Severity = Literal["ERROR", "WARNING", "INFO"]


@dataclass(frozen=True, slots=True)
class Finding:
    """A single actionable validation or inspection finding.

    Optional diagnostic fields retain parser/schema coordinates and technical
    context where the underlying validator provides them.
    """

    rule_id: str
    severity: Severity
    message: str
    path: str | None = None
    recommendation: str | None = None
    line: int | None = None
    column: int | None = None
    category: str | None = None
    source: str | None = None
    technical_detail: str | None = None

    def to_dict(self) -> dict[str, str | int | None]:
        """Return a JSON-friendly representation."""
        return asdict(self)
