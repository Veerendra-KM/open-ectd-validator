"""Shared data models for validation results."""

from dataclasses import asdict, dataclass
from typing import Literal

Severity = Literal["ERROR", "WARNING", "INFO"]


@dataclass(frozen=True, slots=True)
class Finding:
    """A single actionable validation or inspection finding."""

    rule_id: str
    severity: Severity
    message: str
    path: str | None = None
    recommendation: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        """Return a JSON-friendly representation."""
        return asdict(self)
