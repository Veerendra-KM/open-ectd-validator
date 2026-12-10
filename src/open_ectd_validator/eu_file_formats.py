"""EU v3.2.2 accepted-format matrix and location-aware pre-check.

Locations are explicit eCTD locations supplied by a parsed backbone adapter.
This module does not infer regulatory section placement from filenames.
"""
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True, slots=True)
class EUFormatFinding:
    rule_id: str
    severity: str
    path: str
    location: str
    message: str

# Source: EMA, EU Accepted File Formats for eCTD, version 1.0, June 2024.
_ALLOWED: dict[str, frozenset[str]] = {
    ".pdf": frozenset({"M1", "M2", "M3", "M4", "M5"}),
    ".bmp": frozenset({"M1.3.2", "M1.3.3"}),
    ".gif": frozenset({"M1.3.2", "M1.3.3"}),
    ".jpg": frozenset({"M1.3.2", "M1.3.3"}),
    ".jpeg": frozenset({"M1.3.2", "M1.3.3"}),
    ".png": frozenset({"M1.3.2", "M1.3.3"}),
    ".mp4": frozenset({"M1.3", "M2", "M5"}),
    ".dtd": frozenset({"UTIL_DTD"}),
    ".mod": frozenset({"UTIL_DTD"}),
    ".xml": frozenset({"M1.2", "M1.3", "M4", "M5"}),
    ".xsd": frozenset({"M4", "M5"}),
    ".xsl": frozenset({"M1", "M4", "M5", "UTIL_STYLE"}),
    ".csv": frozenset({"M5.3.3.5"}),
    ".svg": frozenset({"M3", "M4", "M5"}),
    ".xpt": frozenset({"M3", "M4", "M5"}),
    ".txt": frozenset({"M5"}),
    ".xlsx": frozenset({"M5"}),
}

def allowed_eu_locations(extension: str) -> frozenset[str]:
    """Return the documented EU locations for a file extension."""
    return _ALLOWED.get(extension.lower(), frozenset())

def validate_eu_file_format(file_path: str | Path, location: str) -> EUFormatFinding | None:
    """Check one referenced file against its resolved eCTD location.

    Location must come from parsed eCTD structure, not a guessed filename.
    Unknown extensions and unsupported combinations are warnings because
    exceptional formats may require authority-specific prior agreement.
    """
    path = Path(file_path)
    extension = path.suffix.lower()
    allowed = _ALLOWED.get(extension)
    normalized_location = location.upper()
    if allowed is not None and normalized_location in allowed:
        return None
    if allowed is None:
        reason = f"Extension '{extension or '[none]'}' is not listed in the EU accepted-format annex."
    else:
        reason = (
            f"Extension '{extension}' is not listed for eCTD location "
            f"'{normalized_location}'. Documented locations: {', '.join(sorted(allowed))}."
        )
    return EUFormatFinding(
        rule_id="EU-FMT-PRE-001",
        severity="WARNING",
        path=str(path),
        location=normalized_location,
        message=reason,
    )
