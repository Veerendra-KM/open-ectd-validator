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
            "text": page_text,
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



def _page_comparison(original_pages: list[dict[str, Any]],
                     replacement_pages: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare pages by ordinal position; page insertions can shift later matches."""
    total = max(len(original_pages), len(replacement_pages))
    pages = []
    for index in range(total):
        old = original_pages[index] if index < len(original_pages) else None
        new = replacement_pages[index] if index < len(replacement_pages) else None
        changes = _line_changes(old.get("text", "") if old else "",
                                new.get("text", "") if new else "")
        status = "added_page" if old is None else "removed_page" if new is None else (
            "text_unavailable" if old.get("status") != "text_extracted" or new.get("status") != "text_extracted"
            else "changed" if changes else "unchanged"
        )
        pages.append({
            "page": index + 1,
            "status": status,
            "original_character_count": old.get("character_count", 0) if old else 0,
            "replacement_character_count": new.get("character_count", 0) if new else 0,
            "changes": changes,
            "original_text": old.get("text", "") if old else "",
            "replacement_text": new.get("text", "") if new else "",
        })
    return {
        "alignment": "ordinal_page_position",
        "pages": [{k: v for k, v in page.items() if k not in ("original_text", "replacement_text")}
                  for page in pages],
        "page_details": pages,
        "changed_pages": [page["page"] for page in pages if page["status"] != "unchanged"],
        "summary": {
            "original_pages": len(original_pages),
            "replacement_pages": len(replacement_pages),
            "changed_pages": sum(page["status"] in ("changed", "added_page", "removed_page") for page in pages),
            "unchanged_pages": sum(page["status"] == "unchanged" for page in pages),
            "unassessed_pages": sum(page["status"] == "text_unavailable" for page in pages),
            "added_pages": sum(page["status"] == "added_page" for page in pages),
            "removed_pages": sum(page["status"] == "removed_page" for page in pages),
        },
    }


def _extract_pdf_tables(path: str | Path) -> dict[str, Any]:
    """Extract PDF table candidates with pdfplumber; return explicit optional status."""
    try:
        import pdfplumber
    except ImportError:
        return {"status": "dependency_unavailable", "pages": [],
                "message": "Install the documents extra to enable structured PDF table extraction."}
    pages = []
    try:
        with pdfplumber.open(str(path)) as pdf:
            for page_number, page in enumerate(pdf.pages, start=1):
                extracted = page.extract_tables() or []
                tables = []
                for table_index, table in enumerate(extracted, start=1):
                    rows = []
                    for row in table or []:
                        rows.append([
                            " ".join(str(cell or "").split()) for cell in (row or [])
                        ])
                    if any(any(cell for cell in row) for row in rows):
                        tables.append({"table_index": table_index, "rows": rows})
                pages.append({"page": page_number, "tables": tables})
    except Exception as exc:
        return {"status": "extraction_error", "pages": [],
                "message": f"PDF table extraction failed: {type(exc).__name__}: {exc}"}
    return {"status": "extracted", "pages": pages,
            "method": "pdfplumber_table_extraction", "note":
            "Extracted table candidates may be incomplete or incorrectly segmented."}


def _compare_structured_tables(original: dict[str, Any],
                               replacement: dict[str, Any]) -> dict[str, Any]:
    if original.get("status") != "extracted" or replacement.get("status") != "extracted":
        return {
            "status": "unavailable",
            "original_status": original.get("status"),
            "replacement_status": replacement.get("status"),
            "changes": [],
            "limitations": [original.get("message", ""), replacement.get("message", "")],
        }
    old_map = {(p["page"], t["table_index"]): t["rows"]
               for p in original.get("pages", []) for t in p.get("tables", [])}
    new_map = {(p["page"], t["table_index"]): t["rows"]
               for p in replacement.get("pages", []) for t in p.get("tables", [])}
    changes = []
    for page, table_index in sorted(set(old_map) | set(new_map)):
        old_rows = old_map.get((page, table_index), [])
        new_rows = new_map.get((page, table_index), [])
        if (page, table_index) not in old_map:
            change_type = "table_added"
        elif (page, table_index) not in new_map:
            change_type = "table_removed"
        elif old_rows != new_rows:
            change_type = "table_modified"
        else:
            continue
        row_changes = []
        for row_index in range(max(len(old_rows), len(new_rows))):
            before = old_rows[row_index] if row_index < len(old_rows) else []
            after = new_rows[row_index] if row_index < len(new_rows) else []
            for column_index in range(max(len(before), len(after))):
                old_cell = before[column_index] if column_index < len(before) else None
                new_cell = after[column_index] if column_index < len(after) else None
                if old_cell != new_cell:
                    row_changes.append({
                        "row": row_index + 1, "column": column_index + 1,
                        "original": old_cell, "replacement": new_cell,
                    })
        changes.append({
            "page": page, "table_index": table_index,
            "change_type": change_type,
            "original_rows": old_rows, "replacement_rows": new_rows,
            "cell_changes": row_changes,
        })
    return {
        "status": "compared", "changes": changes,
        "summary": {
            "tables_added": sum(x["change_type"] == "table_added" for x in changes),
            "tables_removed": sum(x["change_type"] == "table_removed" for x in changes),
            "tables_modified": sum(x["change_type"] == "table_modified" for x in changes),
            "cells_changed": sum(len(x["cell_changes"]) for x in changes),
        },
        "method": "pdfplumber_table_extraction",
        "limitations": [
            "PDF table boundaries are inferred from layout and may be missed or split.",
            "Table matching uses page number and extraction order, not semantic table identity.",
        ],
    }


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

    page_comparison = _page_comparison(original["pages"], replacement["pages"])
    original_tables = _extract_pdf_tables(original["path"])
    replacement_tables = _extract_pdf_tables(replacement["path"])
    structured_tables = _compare_structured_tables(original_tables, replacement_tables)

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
        "page_comparison": page_comparison,
        "structured_table_comparison": structured_tables,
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
            "changed_pages": page_comparison["summary"]["changed_pages"],
            "structured_tables_added": structured_tables.get("summary", {}).get("tables_added", 0),
            "structured_tables_removed": structured_tables.get("summary", {}).get("tables_removed", 0),
            "structured_tables_modified": structured_tables.get("summary", {}).get("tables_modified", 0),
            "structured_table_cells_changed": structured_tables.get("summary", {}).get("cells_changed", 0),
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
            "Heading candidates remain heuristic; structured table extraction is layout-based and may miss or mis-segment tables.",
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
        "impact_assessment_id": (comparison.get("impact_assessment") or {}).get("assessment_id"),
        "candidate_impact_modules": [item.get("module_id") for item in (comparison.get("impact_assessment") or {}).get("candidate_impacts", [])],
        "correlated_finding_count": len((comparison.get("impact_assessment") or {}).get("correlated_findings", [])),
        "note": note.strip(),
        "interpretation": "Evidence link only; no automatic resolution or acceptance decision.",
    })
    result["store_version"] = store.get("store_version", "1.0")
    return result
