"""Human-readable and machine-readable validation report generation."""

import csv
import html
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .analytics import build_quality_analytics
from .diagnostics import analyze_findings
from .models import Finding

SEVERITY_ORDER = {"ERROR": 0, "WARNING": 1, "INFO": 2}
REPORT_DISCLAIMER = (
    "This report describes only the checks implemented and selected for this run. "
    "It is not confirmation of complete eCTD or regulatory compliance."
)
CSV_FIELDS = (
    "finding_id", "severity", "rule_id", "category", "authority", "standard",
    "criterion_id", "criterion_title", "validation_group", "regulatory_severity",
    "domain_id", "domain", "object_type", "failure_mode", "evidence_type",
    "remediation_class", "implementation_scope", "path", "line", "column",
    "message", "recommendation", "source", "technical_detail", "source_url",
)


def build_report(
    findings: Iterable[Finding],
    submission_root: str | Path,
    *,
    application_version: str = "0.4.0",
    generated_at: datetime | None = None,
) -> dict:
    """Build a stable report document from findings and run metadata."""
    root = Path(submission_root).expanduser().resolve()
    items = sorted(
        findings,
        key=lambda item: (
            SEVERITY_ORDER.get(item.severity, 9),
            item.path or "",
            item.line or 0,
            item.rule_id,
        ),
    )
    analysis = analyze_findings(items)
    enriched = analysis['findings']
    severity_counts = Counter(item['severity'] for item in enriched)
    rule_counts = Counter(item['rule_id'] for item in enriched)
    timestamp = generated_at or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return {
        "report_version": "1.1",
        "application": "Open eCTD Validator",
        "application_version": application_version,
        "generated_at": timestamp.astimezone(timezone.utc).isoformat(),
        "submission_root": str(root),
        "summary": {
            "total_findings": len(enriched),
            "errors": severity_counts.get("ERROR", 0),
            "warnings": severity_counts.get("WARNING", 0),
            "information": severity_counts.get("INFO", 0),
            "unique_rules_triggered": len(rule_counts),
            "duplicate_groups": len(analysis["duplicate_groups"]),
            "duplicate_occurrences": analysis["duplicate_occurrences"],
            "result": "FINDINGS_REPORTED" if items else "NO_FINDINGS_FROM_SELECTED_CHECKS",
        },
        "rule_summary": [
            {"rule_id": rule_id, "count": count}
            for rule_id, count in sorted(rule_counts.items())
        ],
        "category_summary": analysis["category_summary"],
        "regulatory_summary": analysis["regulatory_summary"],
        "quality_analytics": build_quality_analytics(enriched),
        "duplicate_groups": analysis["duplicate_groups"],
        "disclaimer": REPORT_DISCLAIMER,
        "findings": enriched,
    }


def write_json_report(report: dict, destination: str | Path) -> Path:
    path = Path(destination)
    path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def _spreadsheet_safe(value: object) -> object:
    """Neutralize spreadsheet formula prefixes in untrusted report values."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\\t", "\\r")):
        return "'" + value
    return value


def write_csv_report(report: dict, destination: str | Path) -> Path:
    path = Path(destination)
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for finding in report.get("findings", []):
            context = finding.get("regulatory_context", {})
            row = dict(finding)
            row.update({
                "authority": context.get("authority"),
                "standard": context.get("standard"),
                "criterion_id": context.get("criterion_id"),
                "criterion_title": context.get("criterion_title"),
                "validation_group": context.get("validation_group"),
                "regulatory_severity": context.get("regulatory_severity"),
                "domain_id": context.get("domain_id"),
                "domain": context.get("domain"),
                "object_type": context.get("object_type"),
                "failure_mode": context.get("failure_mode"),
                "evidence_type": context.get("evidence_type"),
                "remediation_class": context.get("remediation_class"),
                "implementation_scope": context.get("implementation_scope"),
                "source_url": context.get("source_url"),
            })
            writer.writerow({
                key: _spreadsheet_safe(value)
                for key, value in row.items()
            })
    return path


def _cell(value: object) -> str:
    if value is None or value == "":
        return "Not provided"
    return html.escape(str(value))


def render_html_report(report: dict) -> str:
    """Render a self-contained HTML report with no external resources."""
    summary = report["summary"]
    rows = []
    for item in report.get("findings", []):
        severity = _cell(item.get("severity"))
        context = item.get("regulatory_context", {})
        regulatory_detail = " | ".join(
            str(value) for value in (
                context.get("authority"),
                context.get("criterion_id") and f"Criterion {context.get('criterion_id')}",
                context.get("regulatory_severity") and f"Regulatory severity: {context.get('regulatory_severity')}",
                context.get("domain"),
                context.get("failure_mode"),
            ) if value
        )
        rows.append(
            "<tr>"
            f'<td><span class="severity severity-{severity.lower()}">{severity}</span></td>'
            f"<td>{_cell(item.get('finding_id'))}</td>"
            f"<td>{_cell(item.get('rule_id'))}</td>"
            f"<td>{_cell(item.get('category'))}</td>"
            f"<td>{_cell(regulatory_detail)}</td>"
            f"<td>{_cell(item.get('source'))}</td>"
            f"<td>{_cell(item.get('path'))}</td>"
            f"<td>{_cell(item.get('line'))}</td>"
            f"<td>{_cell(item.get('column'))}</td>"
            f"<td>{_cell(item.get('message'))}</td>"
            f"<td>{_cell(item.get('recommendation'))}</td>"
            f"<td>{_cell(item.get('technical_detail'))}</td>"
            "</tr>"
        )
    table_rows = "\n".join(rows) or (
        '<tr><td colspan="12">No findings were produced by the selected checks.</td></tr>'
    )
    rules = "".join(
        f"<li><code>{_cell(item['rule_id'])}</code>: {int(item['count'])}</li>"
        for item in report.get("rule_summary", [])
    ) or "<li>No rule findings.</li>"

    categories = "".join(
        f"<li>{_cell(item['category'])}: {int(item['count'])}</li>"
        for item in report.get("category_summary", [])
    ) or "<li>No categorized findings.</li>"
    duplicates = "".join(
        f"<li><code>{_cell(item['finding_id'])}</code> "
        f"{_cell(item['rule_id'])}: {int(item['occurrence_count'])} occurrences</li>"
        for item in report.get("duplicate_groups", [])
    ) or "<li>No exact duplicate diagnostics detected.</li>"

    profile_execution = report.get("profile_execution", {})
    profile_rules = "".join(
        "<tr>"
        f"<td>{_cell(item.get('rule_id'))}</td>"
        f"<td>{_cell(item.get('title'))}</td>"
        f"<td>{_cell(item.get('status'))}</td>"
        f"<td>{_cell(item.get('execution_mode'))}</td>"
        f"<td>{_cell(item.get('finding_count'))}</td>"
        f"<td>{_cell(item.get('detail'))}</td>"
        "</tr>"
        for item in profile_execution.get("rules", [])
    ) or '<tr><td colspan="6">No regulatory profile was selected.</td></tr>'

    regulatory_summary = report.get("regulatory_summary", {})
    regulatory_domain_rows = "".join(
        f"<li>{_cell(item.get('domain'))}: {int(item.get('count', 0))}</li>"
        for item in regulatory_summary.get("by_domain", [])
    ) or "<li>No classified regulatory domains.</li>"
    failure_mode_rows = "".join(
        f"<li>{_cell(item.get('failure_mode'))}: {int(item.get('count', 0))}</li>"
        for item in regulatory_summary.get("by_failure_mode", [])
    ) or "<li>No classified failure modes.</li>"
    remediation_rows = "".join(
        f"<li>{_cell(item.get('remediation_class'))}: {int(item.get('count', 0))}</li>"
        for item in regulatory_summary.get("by_remediation_class", [])
    ) or "<li>No classified remediation classes.</li>"

    analytics = report.get("quality_analytics", {})
    module_summary = "".join(
        "<li>" + _cell(item["module"]) + ": " + str(int(item["count"])) + "</li>"
        for item in analytics.get("by_module", [])
    ) or "<li>No module assignments.</li>"
    sequence_summary = "".join(
        "<li>" + _cell(item["sequence"]) + ": " + str(int(item["count"])) + "</li>"
        for item in analytics.get("by_sequence", [])
    ) or "<li>No sequence assignments.</li>"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Open eCTD Validator report</title>
<style>
:root {{ color-scheme: light; font-family: Arial, Helvetica, sans-serif; }}
body {{ margin: 2rem auto; padding: 0 1.25rem; max-width: 1440px; color: #172033; }}
h1 {{ margin-bottom: .25rem; }}
.muted {{ color: #526078; }}
.summary {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.25rem 0; }}
.metric {{ border: 1px solid #d8deea; border-radius: 8px; padding: .8rem 1rem; min-width: 120px; }}
.metric strong {{ display: block; font-size: 1.5rem; }}
.notice {{ background: #f4f6fa; border-left: 4px solid #718096; padding: .8rem 1rem; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; font-size: .9rem; }}
th, td {{ text-align: left; vertical-align: top; border-bottom: 1px solid #d8deea; padding: .65rem; }}
th {{ background: #f4f6fa; position: sticky; top: 0; }}
.severity {{ font-weight: 700; }}
.severity-error {{ color: #a61b1b; }}
.severity-warning {{ color: #8a5700; }}
.severity-info {{ color: #285a91; }}
code {{ overflow-wrap: anywhere; }}
@media print {{ body {{ margin: 0; max-width: none; }} th {{ position: static; }} }}
</style>
</head>
<body>
<h1>Open eCTD Validator</h1>
<p class="muted">Validation and inspection report</p>
<p><strong>Submission folder:</strong> <code>{_cell(report.get('submission_root'))}</code></p>
<p><strong>Generated (UTC):</strong> {_cell(report.get('generated_at'))}</p>
<p><strong>Application version:</strong> {_cell(report.get('application_version'))}</p>
<div class="summary">
<div class="metric"><strong>{int(summary.get('total_findings', 0))}</strong>Total findings</div>
<div class="metric"><strong>{int(summary.get('errors', 0))}</strong>Errors</div>
<div class="metric"><strong>{int(summary.get('warnings', 0))}</strong>Warnings</div>
<div class="metric"><strong>{int(summary.get('information', 0))}</strong>Informational</div>
<div class="metric"><strong>{int(summary.get('unique_rules_triggered', 0))}</strong>Rules triggered</div>
<div class="metric"><strong>{int(summary.get('duplicate_groups', 0))}</strong>Duplicate groups</div>
<div class="metric"><strong>{int(summary.get('duplicate_occurrences', 0))}</strong>Additional repeated occurrences</div>
</div>
<p class="notice">{_cell(report.get('disclaimer', REPORT_DISCLAIMER))}</p>
<h2>Regulatory profile execution</h2>
<p><strong>Profile:</strong> {_cell(profile_execution.get('profile_path'))}</p>
<table>
<thead><tr><th>Rule ID</th><th>Rule</th><th>Execution status</th><th>Mode</th><th>Findings</th><th>Execution detail</th></tr></thead>
<tbody>{profile_rules}</tbody>
</table>
<h2>Quality analytics</h2>
<h3>By CTD module</h3>
<ul>{module_summary}</ul>
<h3>By sequence</h3>
<ul>{sequence_summary}</ul>
<h2>Regulatory vocabulary analytics</h2>
<h3>By regulatory domain</h3>
<ul>{regulatory_domain_rows}</ul>
<h3>By failure mode</h3>
<ul>{failure_mode_rows}</ul>
<h3>By remediation class</h3>
<ul>{remediation_rows}</ul>
<h2>Category summary</h2>
<ul>{categories}</ul>
<h2>Rule summary</h2>
<ul>{rules}</ul>
<h2>Exact duplicate diagnostics</h2>
<p>Only matching diagnostic signatures are grouped. Every occurrence remains in the detailed findings below.</p>
<ul>{duplicates}</ul>
<h2>Detailed findings</h2>
<table>
<thead><tr><th>Severity</th><th>Finding ID</th><th>Rule ID</th><th>Category</th><th>Regulatory context</th><th>Source</th><th>File / path</th><th>Line</th><th>Column</th><th>Finding</th><th>Recommended action</th><th>Technical detail</th></tr></thead>
<tbody>{table_rows}</tbody>
</table>
</body>
</html>
"""


def write_html_report(report: dict, destination: str | Path) -> Path:
    path = Path(destination)
    path.write_text(render_html_report(report), encoding="utf-8")
    return path
