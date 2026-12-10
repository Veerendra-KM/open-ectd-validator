"""Local XML/PDF inspection and version-scoped eCTD lifecycle interpretation.

XPath uses libxml2 XPath 1.0 over a hardened local parser. PDF extraction is
text-layer only; scanned-page OCR is intentionally not implied.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any
import re

from lxml import etree


def _safe_xml_parser() -> etree.XMLParser:
    return etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                           recover=False, huge_tree=False)


def _local_file(root: str | Path, relative: str) -> Path:
    base = Path(root).resolve()
    path = (base / relative).resolve()
    if path == base or base not in path.parents:
        raise ValueError("Referenced content file must remain inside the selected submission.")
    if not path.is_file():
        raise FileNotFoundError(relative)
    return path


def evaluate_xpath(root: str | Path, xml_path: str, expression: str,
                   namespaces: dict[str, str] | None = None) -> list[Any]:
    """Evaluate XPath 1.0 without network access or extension functions."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("A non-empty XPath expression is required.")
    if re.search(r"\b(document|collection|unparsed-text)\s*\(", expression, re.I):
        raise ValueError("External-document XPath functions are not supported.")
    path = _local_file(root, xml_path)
    document = etree.parse(str(path), _safe_xml_parser())
    compiled = etree.XPath(expression, namespaces=namespaces or {},
                           extensions={}, regexp=False, smart_strings=False)
    result = compiled(document)
    return result if isinstance(result, list) else [result]


def inspect_pdf(root: str | Path, pdf_path: str, *,
                include_page_text: bool = True) -> dict[str, Any]:
    """Extract PDF metadata, page count and text layer using optional pypdf."""
    path = _local_file(root, pdf_path)
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF analysis requires the optional dependency: pip install -e '.[documents]'") from exc
    reader = PdfReader(str(path), strict=True)
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append({"page": number, "character_count": len(text),
                      "rotation": int(page.get("/Rotate", 0) or 0),
                      "width_points": float(page.mediabox.width),
                      "height_points": float(page.mediabox.height),
                      "annotation_count": len(page.get("/Annots", [])),
                      "text": text if include_page_text else None})
    all_text = "\n".join((page.extract_text() or "") for page in reader.pages)
    return {
        "path": pdf_path, "page_count": len(reader.pages),
        "metadata": {str(key): str(value) for key, value in (reader.metadata or {}).items()},
        "encrypted": bool(reader.is_encrypted),
        "total_text_characters": len(all_text),
        "has_extractable_text": bool(all_text.strip()),
        "pages": pages,
        "analysis_mode": "embedded_text_layer_only",
        "sha256": __import__("hashlib").sha256(path.read_bytes()).hexdigest(),
    }


def interpret_lifecycle_operations(xml_path: str | Path, *,
                                   ectd_version: str = "3.2.2") -> dict[str, Any]:
    """Read leaf operation metadata and report conservative lifecycle semantics.

    This is an interpretation aid, not a substitute for an authority's
    versioned validation criteria. The operation/target relationship is
    surfaced for reviewer confirmation rather than silently auto-corrected.
    """
    if ectd_version not in {"3.2.2"}:
        raise ValueError(f"No lifecycle semantics adapter is registered for eCTD {ectd_version}.")
    document = etree.parse(str(Path(xml_path)), _safe_xml_parser())
    leaves = document.xpath("//*[local-name()='leaf']")
    rows = []
    counts: Counter[str] = Counter()
    allowed = {"new", "replace", "append", "delete"}
    for leaf in leaves:
        operation = (leaf.get("operation") or "unspecified").strip().lower()
        target = leaf.get("modified-file")
        href = leaf.get("{http://www.w3.org/1999/xlink}href") or leaf.get("href")
        status = "review_required"
        notes = []
        if operation not in allowed:
            status = "unsupported_operation"
            notes.append(f"Unrecognised lifecycle operation: {operation}.")
        elif operation == "new":
            status = "new_content"
            if target:
                notes.append("New operation carries a modified-file target; verify against the governing specification.")
        else:
            status = "prior_content_operation"
            if not target:
                notes.append(f"{operation.title()} operation has no modified-file target; confirm whether the governing specification requires one.")
            else:
                notes.append("Target reference is recorded but prior-sequence resolution has not been proven.")
        counts[operation] += 1
        rows.append({
            "operation": operation, "href": href, "modified_file": target,
            "status": status, "notes": notes,
        })
    return {
        "ectd_version": ectd_version, "leaf_count": len(rows),
        "operation_counts": dict(sorted(counts.items())), "leaves": rows,
        "limitations": [
            "The adapter reads operation metadata only; it does not prove cross-sequence target resolution.",
            "Authority-specific exceptions and validation criteria must be layered from a versioned profile.",
            "A reviewer must confirm operation semantics against the governing current specification.",
        ],
    }
