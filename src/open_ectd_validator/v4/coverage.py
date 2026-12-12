"""Machine-readable and human-readable ICH v4.0 Appendix 2 coverage reports."""
from __future__ import annotations
import csv
import json
from pathlib import Path
from typing import Any
from .rule_engine import load_v4_rule_catalog

def build_v4_rule_coverage_report(catalog_path: str | Path | None = None) -> dict[str, Any]:
    payload, rules = load_v4_rule_catalog(catalog_path)
    rows = [{
        "rule_id": rule.rule_id, "category": rule.category, "title": rule.title,
        "source_page": rule.source_page, "applicability": rule.applicability,
        "evaluator": rule.evaluator, "status": rule.status,
    } for rule in rules]
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "rule_pack_id": payload.get("rule_pack_id"),
        "source_guide_version": payload.get("source_guide_version"),
        "release_verification": payload.get("release_verification"),
        "total_rules": len(rows),
        "status_counts": dict(sorted(counts.items())),
        "rules": sorted(rows, key=lambda item: item["rule_id"]),
        "interpretation": (
            "Status describes repository implementation coverage, not regulatory "
            "approval or complete regional validation. Rules requiring history, "
            "regional data, a schema package or a submission root are conditional."
        ),
    }

def render_v4_rule_coverage_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ICH eCTD v4.0 Appendix 2 Rule Coverage", "",
        f"- **ICH Implementation Guide:** {report['source_guide_version']}",
        f"- **Release verification:** {report['release_verification']}",
        f"- **Catalogue rules:** {report['total_rules']}", "",
        "## Coverage by implementation status", "",
        "| Status | Rules |", "|---|---:|",
    ]
    for status, count in report["status_counts"].items():
        lines.append(f"| {status} | {count} |")
    lines.extend([
        "", "## Rule-by-rule inventory", "",
        "| Rule ID | Category | Criterion | Guide page | Status | Applicability |",
        "|---|---|---|---:|---|---|",
    ])
    for rule in report["rules"]:
        title = str(rule["title"]).replace("|", "\\|")
        applicability = str(rule["applicability"]).replace("|", "\\|")
        lines.append(
            f"| {rule['rule_id']} | {rule['category']} | {title} | "
            f"{rule['source_page']} | {rule['status']} | {applicability} |"
        )
    lines.extend([
        "", "## Interpretation", "", report["interpretation"], "",
        "This is the harmonized ICH Appendix 2 inventory. Regional Module 1 "
        "criteria and regional controlled vocabularies are separate tracks.", "",
    ])
    return "\n".join(lines)

def write_v4_rule_coverage_reports(output_directory: str | Path, catalog_path: str | Path | None = None) -> tuple[Path, Path, Path]:
    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)
    report = build_v4_rule_coverage_report(catalog_path)
    json_path = output / "ich_v4_0_v1_7_rule_coverage.json"
    markdown_path = output / "ich_v4_0_v1_7_rule_coverage.md"
    csv_path = output / "ich_v4_0_v1_7_rule_coverage.csv"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_v4_rule_coverage_markdown(report), encoding="utf-8")
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "rule_id", "category", "title", "source_page", "applicability", "evaluator", "status"
        ])
        writer.writeheader()
        writer.writerows(report["rules"])
    return json_path, markdown_path, csv_path
