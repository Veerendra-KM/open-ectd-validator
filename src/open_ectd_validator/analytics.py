"""Module-wise and sequence-wise finding analytics."""

import re
from collections import Counter


def _path_parts(path: str | None) -> list[str]:
    if not path:
        return []
    return [part for part in path.replace("\\", "/").split("/") if part and part != "."]


def locate_finding(path: str | None) -> dict:
    """Infer sequence and CTD module from conventional eCTD path segments."""
    parts = _path_parts(path)
    sequence = next((part for part in parts if re.fullmatch(r"\\d{4}", part)), None)
    module = None
    for part in parts:
        match = re.match(r"^(m[1-5])(?:$|[._-])", part, flags=re.IGNORECASE)
        if match:
            module = match.group(1).upper()
            break
    if module is None:
        for part in parts:
            match = re.match(r"^(1\\.[0-9]+|[2-5])(?:$|[._-])", part)
            if match:
                module = f"M{match.group(1)}"
                break
    return {"sequence": sequence or "Unassigned", "module": module or "Unassigned"}


def build_quality_analytics(findings: list[dict]) -> dict:
    """Count findings by inferred sequence/module and severity."""
    modules: Counter = Counter()
    sequences: Counter = Counter()
    severity: Counter = Counter()
    matrix: Counter = Counter()
    for finding in findings:
        location = locate_finding(finding.get("path"))
        modules[location["module"]] += 1
        sequences[location["sequence"]] += 1
        severity[finding.get("severity", "UNKNOWN")] += 1
        matrix[(location["sequence"], location["module"])] += 1
    return {
        "by_module": [{"module": key, "count": value} for key, value in sorted(modules.items())],
        "by_sequence": [{"sequence": key, "count": value} for key, value in sorted(sequences.items())],
        "by_sequence_and_module": [
            {"sequence": sequence, "module": module, "count": count}
            for (sequence, module), count in sorted(matrix.items())
        ],
        "by_severity": [{"severity": key, "count": value} for key, value in sorted(severity.items())],
    }
