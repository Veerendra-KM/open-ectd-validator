"""Immutable local report snapshot history, stored outside submission packages."""

import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

from .resolution import default_store_path


def history_directory(submission_root):
    """Return the per-submission snapshot directory beside the submission."""
    return default_store_path(submission_root).parent / (Path(default_store_path(submission_root)).stem.replace("-review", "") + "-history")


def save_report_snapshot(submission_root, report):
    """Persist a copy of a report; never writes into the submission package."""
    directory = history_directory(submission_root)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = re.sub(r"[^0-9A-Za-z_-]", "-", report.get("generated_at", "run"))
    destination = directory / f"{stamp}-{uuid4().hex[:8]}.json"
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return destination


def load_report_history(submission_root):
    """Load readable JSON snapshots in chronological order."""
    directory = history_directory(submission_root)
    if not directory.exists():
        return []
    reports = []
    for path in sorted(directory.glob("*.json")):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(report, dict) and isinstance(report.get("findings"), list):
                reports.append(report)
        except (OSError, json.JSONDecodeError):
            continue
    return sorted(reports, key=lambda item: item.get("generated_at", ""))
