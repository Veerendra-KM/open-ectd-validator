"""Evidence-led candidate impact mapping for document content changes."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any
import json
import re
import uuid

from .knowledge_base import load_knowledge_base


def _module_from_path(value: str | None) -> str | None:
    if not value:
        return None
    match = re.search(r"(?:^|[/\\])m([1-5])(?:[/\\]|$)", value, re.IGNORECASE)
    return f"M{match.group(1)}" if match else None


def _section_references(value: str) -> list[str]:
    return list(dict.fromkeys(re.findall(
        r"(?<![A-Za-z0-9])([1-5]\.\d+(?:\.[A-Z])?(?:\.\d+)*)",
        value, flags=re.IGNORECASE,
    )))


def _evidence(comparison: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    for change in comparison.get("text_comparison", {}).get("changes", []):
        items.append({"kind": "text", "change_type": change.get("change_type"),
                      "original": change.get("original_text", []),
                      "replacement": change.get("replacement_text", []),
                      "source": "document_text_comparison"})
    for page in comparison.get("page_comparison", {}).get("page_details", []):
        for change in page.get("changes", []):
            items.append({"kind": "page_text", "page": page.get("page"),
                          "change_type": change.get("change_type"),
                          "original": change.get("original_text", []),
                          "replacement": change.get("replacement_text", []),
                          "source": "page_comparison"})
    for change in comparison.get("structured_table_comparison", {}).get("changes", []):
        items.append({"kind": "table", "page": change.get("page"),
                      "table_index": change.get("table_index"),
                      "change_type": change.get("change_type"),
                      "cell_changes": change.get("cell_changes", []),
                      "source": "structured_table_comparison"})
    for change in comparison.get("metadata_changes", []):
        items.append({"kind": "metadata", "change_type": "modified",
                      "field": change.get("field"), "original": change.get("original"),
                      "replacement": change.get("replacement"),
                      "source": "pdf_metadata_comparison"})
    return items


def build_document_change_impact(
    comparison: dict[str, Any],
    findings: list[dict[str, Any]] | None = None,
    *,
    knowledge_base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Map comparison evidence to candidate CTD locations and related findings.

    Path and explicit section mapping are deterministic. Findings correlate only
    by exact path or shared module. This is a reviewer aid, not causal inference.
    """
    kb = knowledge_base or load_knowledge_base()
    modules = {item["id"]: item for item in kb.get("ctd_modules", [])}
    relationships = {item["rule_id"]: item for item in kb.get("rule_relationships", [])}
    link = comparison.get("lifecycle_link", {}) or {}
    paths = [str(link.get(key) or "") for key in ("href", "modified_file", "resolved_target")]
    paths += [str(comparison.get(key, {}).get("path") or "")
              for key in ("original", "replacement")]
    path_modules = list(dict.fromkeys(
        module for module in (_module_from_path(path) for path in paths) if module
    ))
    evidence = _evidence(comparison)
    text_parts = []
    for item in evidence:
        for key in ("original", "replacement"):
            value = item.get(key, [])
            if isinstance(value, list):
                text_parts.extend(str(part) for part in value)
        for cell in item.get("cell_changes", []):
            text_parts.extend(str(cell.get(key, "")) for key in ("original", "replacement"))
    headings = comparison.get("heading_comparison", {})
    for key in ("added", "removed", "modified"):
        text_parts.extend(str(value) for value in headings.get(key, []))
    sections = _section_references(" ".join(paths + text_parts))

    candidates: dict[str, dict[str, Any]] = {}
    for module_id in path_modules:
        candidates[module_id] = {
            "module_id": module_id, "module_title": modules.get(module_id, {}).get("title", module_id),
            "mapping_basis": ["document_path"], "candidate_sections": [],
            "correlated_finding_indices": [],
        }
    for section in sections:
        module_id = f"M{section[0]}"
        if module_id not in modules:
            continue
        item = candidates.setdefault(module_id, {
            "module_id": module_id, "module_title": modules[module_id].get("title", module_id),
            "mapping_basis": [], "candidate_sections": [],
            "correlated_finding_indices": [],
        })
        if "explicit_section_reference_in_path_or_changed_text" not in item["mapping_basis"]:
            item["mapping_basis"].append("explicit_section_reference_in_path_or_changed_text")
        if section not in item["candidate_sections"]:
            item["candidate_sections"].append(section)

    correlated = []
    for index, finding in enumerate(findings or []):
        if not isinstance(finding, dict):
            continue
        finding_path = str(finding.get("path") or "")
        finding_module = _module_from_path(finding_path)
        relationship = relationships.get(str(finding.get("rule_id") or ""))
        if not finding_module and relationship:
            related = relationship.get("module_ids", [])
            finding_module = related[0] if len(related) == 1 else None
        normalized = finding_path.replace("\\", "/").casefold()
        exact = bool(normalized and any(
            normalized == path.replace("\\", "/").casefold() for path in paths if path
        ))
        same_module = bool(finding_module and finding_module in candidates)
        if exact or same_module:
            correlated.append({
                "finding_index": index, "rule_id": finding.get("rule_id"),
                "severity": finding.get("severity"), "message": finding.get("message"),
                "path": finding.get("path"), "module_id": finding_module,
                "correlation_basis": "exact_document_path" if exact else "same_ctd_module_candidate",
                "knowledge_base_relationship": relationship,
            })
            if finding_module in candidates:
                candidates[finding_module]["correlated_finding_indices"].append(index)

    candidate_list = list(candidates.values())
    for item in candidate_list:
        item["mapping_basis"] = sorted(set(item["mapping_basis"]))
        item["candidate_sections"] = sorted(item["candidate_sections"])
    limitations = [
        "A CTD module inferred from a folder path is a location candidate, not proof of substantive impact.",
        "Section-number detection is lexical and may capture a citation rather than the document's true section.",
        "Finding correlation uses exact path or shared module and does not establish causality.",
        "Knowledge-base relationships may be incomplete for an authority, version or criterion.",
        "No clinical, scientific, legal, regulatory-severity or submission-acceptance conclusion is generated.",
        "A reviewer must confirm applicability, governing specification, product and submission context.",
    ]
    return {
        "assessment_id": uuid.uuid4().hex,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "candidate_mapping",
        "comparison_id": comparison.get("comparison_id"),
        "lifecycle_link": {key: link.get(key) for key in (
            "document_id", "sequence", "operation", "leaf_id", "href",
            "modified_file", "resolved_target") if link.get(key) is not None},
        "summary": {
            "change_evidence_items": len(evidence),
            "candidate_modules": len(candidate_list),
            "candidate_sections": sum(len(item["candidate_sections"]) for item in candidate_list),
            "correlated_findings": len(correlated),
            "unmapped_change_evidence": bool(evidence and not candidate_list),
        },
        "candidate_impacts": candidate_list,
        "correlated_findings": correlated,
        "change_evidence": evidence,
        "review_decision": {"status": "not_reviewed", "reviewer": None,
                            "decision": None, "note": None},
        "interpretation": (
            "Candidate impact mapping for human review only. It does not determine "
            "regulatory impact, compliance, clinical significance or authority acceptance."
        ),
        "limitations": limitations,
    }


def render_document_impact_html(assessment: dict[str, Any]) -> str:
    rows = []
    for item in assessment.get("candidate_impacts", []):
        rows.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            escape(str(item["module_id"])), escape(str(item["module_title"])),
            escape(", ".join(item.get("candidate_sections", [])) or "Not identified"),
            escape(", ".join(item.get("mapping_basis", []))),
        ))
    findings = "".join("<li><strong>{}</strong> [{}] {} <small>({})</small></li>".format(
        escape(str(item.get("rule_id") or "Unspecified rule")),
        escape(str(item.get("severity") or "Unspecified")),
        escape(str(item.get("message") or "")),
        escape(str(item.get("correlation_basis") or "")),
    ) for item in assessment.get("correlated_findings", []))
    if not findings:
        findings = "<li>No findings correlated by the configured matching rules.</li>"
    limitations = "".join(f"<li>{escape(value)}</li>" for value in assessment.get("limitations", []))
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>Document Change Impact</title>"
        "<style>body{font:15px system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem}"
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccd2da;padding:.6rem;text-align:left}"
        "th{background:#eef1f5}.notice{padding:1rem;background:#f3f5f8}</style>"
        "<h1>Document Change Impact Assessment</h1>"
        f"<p>Status: {escape(str(assessment.get('status')))}</p>"
        f"<p class='notice'>{escape(str(assessment.get('interpretation')))}</p>"
        "<h2>Candidate CTD locations</h2><table><thead><tr><th>Module</th><th>Title</th>"
        "<th>Candidate sections</th><th>Mapping basis</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table><h2>Correlated findings</h2><ul>"
        + findings + "</ul><h2>Limitations</h2><ul>" + limitations + "</ul></html>"
    )


def write_document_impact_json(assessment: dict[str, Any], destination: str | Path) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(assessment, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
