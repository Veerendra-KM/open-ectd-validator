"""Local regulatory specification document extraction and version comparison.

The comparator reports textual differences and traceable identifiers. It does not
interpret legal effect, determine applicability, or certify regulatory compliance.
"""
from __future__ import annotations

from datetime import datetime, timezone
from difflib import SequenceMatcher
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import csv
import io
import json
from pathlib import Path
import re
from typing import Any
import xml.etree.ElementTree as ET

from .semantic_change import classify_change_hunks

SUPPORTED_EXTENSIONS = {
    ".txt", ".md", ".csv", ".tsv", ".html", ".htm", ".xml",
    ".json", ".yaml", ".yml", ".pdf", ".docx", ".xlsx",
}
CRITERION_PATTERNS = (
    re.compile(r"\b(?:criterion|criteria|rule|validation\s+rule|code)\s*(?:no\.?|id\.?|#|:)?\s*([A-Z]{0,8}[-_ ]?\d{1,6}(?:[-_.]\d{1,6})?)\b", re.I),
    re.compile(r"\b((?:FDA|EU|EMA|HC|TGA|PMDA|ICH)[-_ ]?(?:CRIT|VAL|M1|RULE)[-_ ]?\d{1,6})\b", re.I),
)
DATE_PATTERN = re.compile(
    r"\b(?:effective(?:\s+from|\s+date)?|implementation\s+date|mandatory\s+from|"
    r"published\s+on|date\s+of\s+issue)\s*[:\-]?\s*"
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
    r"\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})",
    re.I,
)


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if text:
            self.parts.append(text)


def _decode_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode text document: {path.name}")


def extract_document(path: str | Path) -> dict[str, Any]:
    """Extract searchable text from common regulatory document formats."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Document does not exist: {source}")
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type {suffix or '(no extension)'}. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    raw = source.read_bytes()
    digest = sha256(raw).hexdigest()
    warnings: list[str] = []
    if suffix in {".txt", ".md", ".csv", ".tsv", ".yaml", ".yml", ".json"}:
        text = _decode_text(source)
    elif suffix in {".html", ".htm"}:
        parser = _TextExtractor()
        parser.feed(_decode_text(source))
        text = "\n".join(parser.parts)
    elif suffix == ".xml":
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("XML comparison does not process DTD or entity declarations.")
        try:
            root = ET.fromstring(raw)
            lines = []
            for element in root.iter():
                value = " ".join(part.strip() for part in element.itertext() if part.strip())
                if value:
                    lines.append(value)
            text = "\n".join(lines)
        except ET.ParseError as exc:
            raise ValueError(f"Malformed XML document: {exc}") from exc
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("PDF comparison requires the optional 'documents' dependencies.") from exc
        reader = PdfReader(str(source))
        pages = []
        for index, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if not page_text.strip():
                warnings.append(f"Page {index} has no extractable text; it may be scanned.")
            pages.append(f"[Page {index}]\n{page_text}")
        text = "\n".join(pages)
    elif suffix == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise ValueError("DOCX comparison requires the optional 'documents' dependencies.") from exc
        document = Document(str(source))
        parts = []
        for paragraph in document.paragraphs:
            if paragraph.text.strip():
                parts.append(paragraph.text)
        for table_index, table in enumerate(document.tables, start=1):
            parts.append(f"[Table {table_index}]")
            for row in table.rows:
                parts.append(" | ".join(cell.text.replace("\n", " / ") for cell in row.cells))
        text = "\n".join(parts)
    else:  # XLSX
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise ValueError("XLSX comparison requires the optional 'documents' dependencies.") from exc
        workbook = load_workbook(source, read_only=True, data_only=True)
        parts = []
        for sheet in workbook.worksheets:
            parts.append(f"[Worksheet: {sheet.title}]")
            for row in sheet.iter_rows():
                values = [f"{cell.coordinate}={cell.value}" for cell in row if cell.value is not None]
                if values:
                    parts.append(" | ".join(values))
        workbook.close()
        text = "\n".join(parts)

    normalized_lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    normalized_lines = [line for line in normalized_lines if line]
    if not normalized_lines:
        warnings.append("No extractable text was found in this document.")
    return {
        "path": str(source.resolve()),
        "filename": source.name,
        "format": suffix.lstrip(".").upper(),
        "sha256": digest,
        "byte_size": len(raw),
        "line_count": len(normalized_lines),
        "text": "\n".join(normalized_lines),
        "lines": normalized_lines,
        "warnings": warnings,
    }


def _section_key(line: str, index: int) -> str | None:
    """Conservative heading detection; numeric sections and explicit headings only."""
    candidate = line.strip()
    if len(candidate) > 140:
        return None
    if candidate.startswith("#"):
        return candidate.lstrip("# ").strip().casefold()
    if re.match(r"^(?:\d+(?:\.\d+){0,5}|[A-Z][.)])\s+\S", candidate):
        return candidate.casefold()
    if candidate.isupper() and len(candidate.split()) <= 12 and len(candidate) > 3:
        return candidate.casefold()
    return None


def _sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "Document preamble"
    sections[current] = []
    occurrence: dict[str, int] = {}
    for index, line in enumerate(lines):
        heading = _section_key(line, index)
        if heading:
            occurrence[heading] = occurrence.get(heading, 0) + 1
            current = heading if occurrence[heading] == 1 else f"{heading} [{occurrence[heading]}]"
            sections[current] = [line]
        else:
            sections.setdefault(current, []).append(line)
    return sections


def _changed_hunks(old_lines: list[str], new_lines: list[str]) -> list[dict[str, Any]]:
    matcher = SequenceMatcher(a=old_lines, b=new_lines, autojunk=True)
    hunks = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        hunks.append({
            "change_type": {"replace": "modified", "delete": "removed", "insert": "added"}[tag],
            "old_line_start": i1 + 1 if i2 > i1 else None,
            "old_line_end": i2 if i2 > i1 else None,
            "new_line_start": j1 + 1 if j2 > j1 else None,
            "new_line_end": j2 if j2 > j1 else None,
            "old_text": old_lines[i1:i2],
            "new_text": new_lines[j1:j2],
        })
    return hunks


def _extract_identifiers(lines: list[str]) -> dict[str, list[str]]:
    criteria = set()
    dates = set()
    for line in lines:
        for pattern in CRITERION_PATTERNS:
            for match in pattern.finditer(line):
                criteria.add(match.group(1).upper().replace(" ", "-"))
        for match in DATE_PATTERN.finditer(line):
            dates.add(match.group(1))
    return {"candidate_criterion_ids": sorted(criteria), "candidate_dates": sorted(dates)}


def _trace_candidate_identifiers(candidate_ids: list[str]) -> list[dict[str, Any]]:
    """Resolve exact identifier matches to curated criteria and rule relationships."""
    from .knowledge_base import load_knowledge_base

    kb = load_knowledge_base()
    matches = []
    for candidate in candidate_ids:
        normalized = candidate.casefold().replace("_", "-").replace(" ", "-")
        for criterion in kb.get("criteria", []):
            full_id = str(criterion.get("id", "")).casefold().replace("_", "-")
            criterion_id = str(criterion.get("criterion_id", "")).casefold()
            if normalized == full_id or (candidate.isdigit() and candidate == criterion_id):
                matches.append({
                    "candidate_identifier": candidate,
                    "match_type": "exact_criterion_id",
                    "criterion_id": criterion.get("id"),
                    "authority": criterion.get("authority"),
                    "title": criterion.get("title"),
                    "implementation_status": criterion.get("implementation_status"),
                    "source_ids": criterion.get("source_ids", []),
                })
        for relationship in kb.get("rule_relationships", []):
            rule_id = str(relationship.get("rule_id", "")).casefold().replace("_", "-")
            if normalized == rule_id:
                matches.append({
                    "candidate_identifier": candidate,
                    "match_type": "exact_rule_relationship",
                    "rule_id": relationship.get("rule_id"),
                    "title": relationship.get("title", ""),
                    "authority": relationship.get("authority", ""),
                    "source_ids": relationship.get("source_ids", []),
                })
    return matches


def compare_specification_versions(old_path: str | Path, new_path: str | Path,
                                   *, comparison_id: str | None = None) -> dict[str, Any]:
    """Compare two documents and produce traceable, non-interpretive change evidence."""
    old = extract_document(old_path)
    new = extract_document(new_path)
    if old["sha256"] == new["sha256"]:
        identical = True
    else:
        identical = False
    old_sections = _sections(old["lines"])
    new_sections = _sections(new["lines"])
    section_changes = []
    for section in sorted(set(old_sections) | set(new_sections)):
        before = old_sections.get(section, [])
        after = new_sections.get(section, [])
        if before == after:
            continue
        section_changes.append({
            "section": section,
            "change_type": (
                "added" if not before else "removed" if not after else "modified"
            ),
            "old_line_count": len(before),
            "new_line_count": len(after),
            "hunks": _changed_hunks(before, after),
        })
    hunks = _changed_hunks(old["lines"], new["lines"])
    old_ids = set(_extract_identifiers(old["lines"])["candidate_criterion_ids"])
    new_ids = set(_extract_identifiers(new["lines"])["candidate_criterion_ids"])
    old_dates = set(_extract_identifiers(old["lines"])["candidate_dates"])
    new_dates = set(_extract_identifiers(new["lines"])["candidate_dates"])
    knowledge_base_matches = _trace_candidate_identifiers(sorted(old_ids | new_ids))
    semantic_classification = classify_change_hunks(hunks)
    summary = {
        "identical_content": identical,
        "old_line_count": old["line_count"],
        "new_line_count": new["line_count"],
        "added_hunks": sum(item["change_type"] == "added" for item in hunks),
        "removed_hunks": sum(item["change_type"] == "removed" for item in hunks),
        "modified_hunks": sum(item["change_type"] == "modified" for item in hunks),
        "changed_sections": len(section_changes),
        "candidate_criteria_added": sorted(new_ids - old_ids),
        "candidate_criteria_removed": sorted(old_ids - new_ids),
        "candidate_criteria_retained": sorted(old_ids & new_ids),
        "candidate_dates_added": sorted(new_dates - old_dates),
        "candidate_dates_removed": sorted(old_dates - new_dates),
        "semantic_category_counts": semantic_classification["category_counts"],
    }
    return {
        "schema_version": 1,
        "comparison_id": comparison_id or f"SPEC-COMP-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "comparison_method": "Normalized extracted text; SequenceMatcher; conservative section headings.",
        "old_document": {key: old[key] for key in ("path", "filename", "format", "sha256", "byte_size", "line_count", "warnings")},
        "new_document": {key: new[key] for key in ("path", "filename", "format", "sha256", "byte_size", "line_count", "warnings")},
        "summary": summary,
        "section_changes": section_changes,
        "change_hunks": hunks,
        "candidate_identifiers": {
            "old": _extract_identifiers(old["lines"]),
            "new": _extract_identifiers(new["lines"]),
        },
        "knowledge_base_traceability": knowledge_base_matches,
        "semantic_classification": semantic_classification,
        "review_status": "Pending human regulatory review",
        "interpretation": {
            "regulatory_impact_confirmed": False,
            "effective_date_change_confirmed": False,
            "implementation_action_assigned": False,
        },
        "limitations": [
            "Text extraction may omit scanned pages, images, complex tables, annotations or layout context.",
            "PDF and office-document extraction order may differ from visual reading order.",
            "Section matching uses conservative heading heuristics and may split or merge sections.",
            "Candidate criterion IDs and dates are text matches, not verified regulatory identifiers or effective dates.",
            "A textual difference does not establish a regulatory requirement change or legal applicability.",
            "A human reviewer must inspect the source documents and confirm affected rules, profiles and applications.",
        ],
    }


def write_comparison_json(report: dict[str, Any], destination: str | Path) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def render_comparison_html(report: dict[str, Any]) -> str:
    summary = report["summary"]
    metrics = [
        ("Changed sections", summary["changed_sections"]),
        ("Added hunks", summary["added_hunks"]),
        ("Removed hunks", summary["removed_hunks"]),
        ("Modified hunks", summary["modified_hunks"]),
    ]
    metric_html = "".join(
        f"<div class='metric'><strong>{escape(str(value))}</strong><span>{escape(label)}</span></div>"
        for label, value in metrics
    )
    sections = []
    for item in report["section_changes"]:
        hunks = []
        for hunk in item["hunks"]:
            old = "\n".join(hunk["old_text"])
            new = "\n".join(hunk["new_text"])
            hunks.append(
                f"<div class='hunk'><b>{escape(hunk['change_type'].title())}</b>"
                f"<div class='old'><b>Previous</b><pre>{escape(old)}</pre></div>"
                f"<div class='new'><b>Current</b><pre>{escape(new)}</pre></div></div>"
            )
        sections.append(
            f"<details open><summary>{escape(item['section'])} "
            f"<small>{escape(item['change_type'])}</small></summary>{''.join(hunks)}</details>"
        )
    old_doc, new_doc = report["old_document"], report["new_document"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Specification comparison</title>
<style>
body{{font:14px/1.5 Arial,sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#202733}}
.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.metric{{border:1px solid #ccd3dc;border-radius:8px;padding:14px;display:flex;flex-direction:column}}
.metric strong{{font-size:24px}}.metric span,small{{color:#596579}}
details{{border:1px solid #ccd3dc;border-radius:8px;margin:12px 0;padding:12px}}
summary{{font-weight:700;cursor:pointer}}.hunk{{border-top:1px solid #ddd;margin-top:10px;padding-top:10px}}
.old,.new{{padding:8px;margin:8px 0;border-radius:5px;background:#f4f5f7}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0}}
code{{overflow-wrap:anywhere}}.warning{{border-left:4px solid #c58a20;padding:10px;background:#fff8e8}}
</style></head><body>
<h1>Regulatory specification version comparison</h1>
<p><b>Comparison ID:</b> {escape(report['comparison_id'])}<br>
<b>Generated:</b> {escape(report['generated_at'])}</p>
<h2>Documents</h2><p><b>Previous:</b> {escape(old_doc['filename'])} ({escape(old_doc['format'])})<br>
SHA-256: <code>{escape(old_doc['sha256'])}</code></p>
<p><b>Current:</b> {escape(new_doc['filename'])} ({escape(new_doc['format'])})<br>
SHA-256: <code>{escape(new_doc['sha256'])}</code></p>
<div class="metrics">{metric_html}</div>
<h2>Changed sections and text hunks</h2>{''.join(sections) or '<p>No textual differences detected.</p>'}
<h2>Candidate identifiers and dates</h2><pre>{escape(json.dumps(report['summary'], indent=2, ensure_ascii=False))}</pre>
<h2>Exact knowledge-base matches</h2><pre>{escape(json.dumps(report.get('knowledge_base_traceability', []), indent=2, ensure_ascii=False))}</pre>
<h2>Candidate semantic classifications</h2><pre>{escape(json.dumps(report.get('semantic_classification', {}), indent=2, ensure_ascii=False))}</pre>
<div class="warning"><b>Human review required.</b> Textual changes, candidate identifiers and dates are not a determination of regulatory impact, applicability or compliance.</div>
<h2>Limitations</h2><ul>{''.join(f'<li>{escape(item)}</li>' for item in report['limitations'])}</ul>
</body></html>"""


def write_comparison_html(report: dict[str, Any], destination: str | Path) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_comparison_html(report), encoding="utf-8")
    return path


def _safe_csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\\t", "\\r")):
        return "'" + value
    return value


def write_comparison_csv(report: dict[str, Any], destination: str | Path) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "section", "change_type", "semantic_categories",
            "old_line_start", "old_line_end", "new_line_start",
            "new_line_end", "old_text", "new_text",
        ])
        for section in report["section_changes"]:
            for hunk in section["hunks"]:
                categories = classify_change_hunks([hunk])["classifications"][0]["classifications"]
                labels = "; ".join(item["category"] for item in categories)
                writer.writerow([_safe_csv_cell(value) for value in [
                    section["section"], hunk["change_type"], labels,
                    hunk["old_line_start"], hunk["old_line_end"],
                    hunk["new_line_start"], hunk["new_line_end"],
                    "\n".join(hunk["old_text"]), "\n".join(hunk["new_text"]),
                ]])
    return path
