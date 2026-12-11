"""Local PDF content comparison linked to eCTD v3.2.2 lifecycle evidence.

The engine compares embedded text and basic PDF metadata. It does not perform
OCR, visual-diff analysis, table-cell reconstruction, or regulatory assessment.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import hashlib
import re
import uuid


def _read_pdf(path: str | Path) -> dict[str, Any]:
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise ValueError(f"Symbolic-link PDF paths are not supported: {candidate}")
    source = candidate.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"PDF is not a regular local file: {source}")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "PDF comparison requires pypdf. Install with: pip install -e '.[documents]'"
        ) from exc

    reader = PdfReader(str(source), strict=True)
    if reader.is_encrypted:
        return {
            "path": str(source), "sha256": digest, "status": "encrypted",
            "metadata": {}, "page_count": None, "pages": [],
            "text": "", "has_extractable_text": False,
        }

    pages = []
    extracted = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
            extraction_status = "text_extracted" if page_text.strip() else "no_text_layer"
        except Exception as exc:  # malformed content streams can fail per page
            page_text = ""
            extraction_status = "extraction_error"
        extracted.append(page_text)
        pages.append({
            "page": number,
            "character_count": len(page_text),
            "status": extraction_status,
        })
    text = "\n".join(extracted).replace("\r\n", "\n").replace("\r", "\n")
    metadata = {
        str(key): str(value) for key, value in (reader.metadata or {}).items()
        if value is not None
    }
    return {
        "path": str(source), "sha256": digest, "status": "analyzed",
        "metadata": metadata, "page_count": len(reader.pages), "pages": pages,
        "text": text, "has_extractable_text": bool(text.strip()),
    }


def _line_changes(before: str, after: str) -> list[dict[str, Any]]:
    old_lines = before.splitlines()
    new_lines = after.splitlines()
    matcher = SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    changes = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        changes.append({
            "change_type": {
                "insert": "added", "delete": "removed", "replace": "modified",
            }[tag],
            "original_line_start": i1 + 1 if i2 > i1 else None,
            "original_line_end": i2 if i2 > i1 else None,
            "replacement_line_start": j1 + 1 if j2 > j1 else None,
            "replacement_line_end": j2 if j2 > j1 else None,
            "original_text": old_lines[i1:i2],
            "replacement_text": new_lines[j1:j2],
        })
    return changes


def _heading_candidates(text: str) -> dict[str, list[str]]:
    candidates = []
    for raw in text.splitlines():
        line = " ".join(raw.split()).strip()
        if not line or len(line) > 140:
            continue
        numbered = bool(re.match(r"^(?:\d+(?:\.\d+)*|[A-Z]\.\d+)\s+\S", line))
        uppercase = len(line) >= 4 and line.upper() == line and any(c.isalpha() for c in line)
        if numbered or uppercase:
            candidates.append(line)
    return {"candidates": candidates, "detection": "heuristic_numbered_or_uppercase_lines"}


def _table_candidates(text: str) -> dict[str, list[str]]:
    candidates = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if "|" in line or "\t" in line or re.search(r"\S(?: {2,})\S", line):
            candidates.append(" ".join(line.split()))
    return {"candidates": candidates, "detection": "heuristic_delimited_or_multi_column_lines"}


def compare_pdf_documents(
    original_path: str | Path,
    replacement_path: str | Path,
    *,
    lifecycle_event: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare two local PDFs and optionally bind the result to a lifecycle event."""
    original = _read_pdf(original_path)
    replacement = _read_pdf(replacement_path)
    comparison_id = uuid.uuid4().hex
    if original["status"] != "analyzed" or replacement["status"] != "analyzed":
        return {
            "comparison_id": comparison_id, "status": "not_comparable",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "lifecycle_link": {
                "document_id": (lifecycle_event or {}).get("document_id"),
                "sequence": (lifecycle_event or {}).get("sequence"),
                "operation": (lifecycle_event or {}).get("operation"),
                "leaf_id": (lifecycle_event or {}).get("leaf_id"),
                "href": (lifecycle_event or {}).get("href"),
                "modified_file": (lifecycle_event or {}).get("modified_file"),
                "resolved_target": (lifecycle_event or {}).get("resolved_target"),
                "event_status": (lifecycle_event or {}).get("status"),
            },
            "original": {k: v for k, v in original.items() if k != "text"},
            "replacement": {k: v for k, v in replacement.items() if k != "text"},
            "summary": {"added_lines": 0, "removed_lines": 0, "modified_blocks": 0},
            "document_summary": "Text comparison was not performed because at least one PDF is encrypted.",
            "limitations": ["At least one PDF is encrypted; text comparison was not performed."],
        }

    if not original["has_extractable_text"] or not replacement["has_extractable_text"]:
        text_status = "text_layer_missing"
        changes = []
    else:
        text_status = "compared"
        changes = _line_changes(original["text"], replacement["text"])

    counts = {
        "added_lines": sum(len(row["replacement_text"]) for row in changes
                           if row["change_type"] == "added"),
        "removed_lines": sum(len(row["original_text"]) for row in changes
                             if row["change_type"] == "removed"),
        "modified_blocks": sum(row["change_type"] == "modified" for row in changes),
    }
    old_headings = _heading_candidates(original["text"])["candidates"]
    new_headings = _heading_candidates(replacement["text"])["candidates"]
    old_tables = _table_candidates(original["text"])["candidates"]
    new_tables = _table_candidates(replacement["text"])["candidates"]
    metadata_keys = sorted(set(original["metadata"]) | set(replacement["metadata"]))
    metadata_changes = [
        {"key": key, "original": original["metadata"].get(key),
         "replacement": replacement["metadata"].get(key)}
        for key in metadata_keys
        if original["metadata"].get(key) != replacement["metadata"].get(key)
    ]

    event = dict(lifecycle_event or {})
    result = {
        "comparison_id": comparison_id,
        "status": "completed" if text_status == "compared" else text_status,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "lifecycle_link": {
            "document_id": event.get("document_id"),
            "sequence": event.get("sequence"),
            "operation": event.get("operation"),
            "leaf_id": event.get("leaf_id"),
            "href": event.get("href"),
            "modified_file": event.get("modified_file"),
            "resolved_target": event.get("resolved_target"),
            "event_status": event.get("status"),
        },
        "original": {k: v for k, v in original.items() if k != "text"},
        "replacement": {k: v for k, v in replacement.items() if k != "text"},
        "text_comparison": {"status": text_status, "changes": changes},
        "heading_comparison": {
            "original": old_headings, "replacement": new_headings,
            "added": [x for x in new_headings if x not in old_headings],
            "removed": [x for x in old_headings if x not in new_headings],
            "detection": "heuristic_numbered_or_uppercase_lines",
        },
        "table_comparison": {
            "original_candidates": old_tables, "replacement_candidates": new_tables,
            "added_candidates": [x for x in new_tables if x not in old_tables],
            "removed_candidates": [x for x in old_tables if x not in new_tables],
            "detection": "heuristic_delimited_or_multi_column_lines",
        },
        "metadata_changes": metadata_changes,
        "summary": {
            **counts,
            "heading_candidates_added": len([x for x in new_headings if x not in old_headings]),
            "heading_candidates_removed": len([x for x in old_headings if x not in new_headings]),
            "table_line_candidates_added": len([x for x in new_tables if x not in old_tables]),
            "table_line_candidates_removed": len([x for x in old_tables if x not in new_tables]),
            "metadata_fields_changed": len(metadata_changes),
            "original_pages": original["page_count"],
            "replacement_pages": replacement["page_count"],
        },
        "document_summary": (
            f"Compared {original['page_count']} original page(s) with "
            f"{replacement['page_count']} replacement page(s): "
            f"{counts['added_lines']} line(s) added, {counts['removed_lines']} removed, "
            f"{counts['modified_blocks']} modified block(s), and "
            f"{len(metadata_changes)} metadata field(s) changed."
            if text_status == "compared" else
            "The PDFs were opened, but at least one document has no extractable text layer. "
            "No text-change conclusion is available."
        ),
        "limitations": [
            "Text extraction uses the embedded PDF text layer only; no OCR is performed.",
            "Heading and table detection are heuristic candidates, not semantic or cell-level analysis.",
            "Text order can differ from visual reading order; columns, figures and complex tables may be incomplete.",
            "Metadata changes are literal PDF metadata differences, not proof of document identity or authenticity.",
            "A text difference does not establish clinical, scientific, regulatory or visual significance.",
            "Lifecycle linkage records supplied event metadata; it does not prove authority acceptance or remediation.",
        ],
    }
    return result


def link_comparison_to_audit_trail(
    store: dict[str, Any],
    comparison: dict[str, Any],
    *,
    reviewer: str,
    note: str = "",
) -> dict[str, Any]:
    """Append a content-comparison evidence event to the reviewer sidecar audit log."""
    if not reviewer.strip():
        raise ValueError("A reviewer name or identifier is required to record audit evidence.")
    if not comparison.get("comparison_id"):
        raise ValueError("A comparison ID is required.")
    result = dict(store)
    result["resolutions"] = dict(store.get("resolutions", {}))
    result["audit_events"] = list(store.get("audit_events", []))
    link = comparison.get("lifecycle_link", {})
    result["audit_events"].append({
        "event_id": uuid.uuid4().hex,
        "finding_id": None,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "actor": reviewer.strip(),
        "event_type": "document_content_comparison_recorded",
        "document_id": link.get("document_id"),
        "sequence": link.get("sequence"),
        "lifecycle_operation": link.get("operation"),
        "lifecycle_leaf_id": link.get("leaf_id"),
        "comparison_id": comparison["comparison_id"],
        "original_sha256": comparison.get("original", {}).get("sha256"),
        "replacement_sha256": comparison.get("replacement", {}).get("sha256"),
        "summary": dict(comparison.get("summary", {})),
        "note": note.strip(),
        "interpretation": "Evidence link only; no automatic resolution or acceptance decision.",
    })
    result["store_version"] = store.get("store_version", "1.0")
    return result
