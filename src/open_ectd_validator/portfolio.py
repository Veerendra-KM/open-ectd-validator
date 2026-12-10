"""Cross-submission portfolio intelligence built from local report snapshots and review sidecars."""

from collections import Counter, defaultdict
from datetime import datetime, timezone


def _time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def build_portfolio_metrics(projects, *, as_of=None, overdue_after_hours=72):
    """Aggregate project records. Each record has metadata, reports and optional resolutions."""
    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    projects = list(projects)
    all_findings = []
    rule_counts, authority_counts, product_counts, application_counts = Counter(), Counter(), Counter(), Counter()
    status_counts = Counter()
    overdue, bottlenecks = [], []
    project_rows, trends = [], []
    for project in projects:
        metadata = project.get("metadata") or {}
        project_id = str(metadata.get("project") or metadata.get("project_id") or "Unassigned project")
        product = str(metadata.get("product") or "Unspecified")
        application = str(metadata.get("application") or "Unspecified")
        authority = str(metadata.get("authority") or "Unspecified")
        product_counts[product] += 1
        application_counts[application] += 1
        authority_counts[authority] += 1
        reports = sorted(project.get("reports") or [], key=lambda r: r.get("generated_at") or "")
        latest = reports[-1] if reports else {"findings": [], "summary": {}}
        decisions = (project.get("resolutions") or {}).get("resolutions", {})
        findings = []
        for raw in latest.get("findings", []):
            finding = dict(raw)
            review = dict(decisions.get(finding.get("finding_id"), finding.get("review") or {}))
            review.setdefault("status", "Open")
            review.setdefault("reviewer", "")
            finding["review"] = review
            findings.append(finding)
            all_findings.append({**finding, "project": project_id, "product": product,
                                 "application": application, "authority": authority})
            rule_counts[finding.get("rule_id", "Unknown")] += 1
            status = review["status"]
            status_counts[status] += 1
            opened = _time(review.get("created_at") or review.get("updated_at"))
            age_hours = max(0.0, (now - opened).total_seconds() / 3600) if opened else None
            if status in {"Open", "In Review"} and age_hours is not None and age_hours >= overdue_after_hours:
                overdue.append({
                    "project": project_id, "product": product, "application": application,
                    "authority": authority, "finding_id": finding.get("finding_id"),
                    "rule_id": finding.get("rule_id"), "status": status,
                    "reviewer": review.get("reviewer") or "Unassigned",
                    "age_hours": round(age_hours, 1),
                })
            if status in {"Open", "In Review"} and age_hours is not None:
                bottlenecks.append({
                    "project": project_id, "finding_id": finding.get("finding_id"),
                    "rule_id": finding.get("rule_id"), "status": status,
                    "age_hours": round(age_hours, 1), "authority": authority,
                })
        summary = latest.get("summary") or {}
        project_rows.append({
            "project": project_id, "product": product, "application": application,
            "authority": authority, "snapshot_count": len(reports),
            "latest_findings": summary.get("total_findings", len(findings)),
            "errors": summary.get("errors", sum(x.get("severity") == "ERROR" for x in findings)),
            "warnings": summary.get("warnings", sum(x.get("severity") == "WARNING" for x in findings)),
            "open_reviews": sum(x["review"]["status"] in {"Open", "In Review"} for x in findings),
            "latest_generated_at": latest.get("generated_at"),
        })
        for index, report in enumerate(reports, start=1):
            report_findings = report.get("findings", [])
            trends.append({
                "project": project_id, "product": product, "application": application,
                "authority": authority, "run": index, "generated_at": report.get("generated_at"),
                "total_findings": len(report_findings),
                "errors": sum(x.get("severity") == "ERROR" for x in report_findings),
                "warnings": sum(x.get("severity") == "WARNING" for x in report_findings),
            })

    overdue.sort(key=lambda x: x["age_hours"], reverse=True)
    bottlenecks.sort(key=lambda x: x["age_hours"], reverse=True)
    recurring = [{"rule_id": key, "count": value} for key, value in rule_counts.most_common()]
    return {
        "project_count": len(projects),
        "submission_count": sum(len(x.get("reports") or []) > 0 for x in projects),
        "latest_finding_count": len(all_findings),
        "review_status": {key: status_counts.get(key, 0) for key in ("Open", "In Review", "Resolved", "Accepted")},
        "by_authority": [{"authority": k, "projects": v} for k, v in sorted(authority_counts.items())],
        "by_product": [{"product": k, "projects": v} for k, v in sorted(product_counts.items())],
        "by_application": [{"application": k, "projects": v} for k, v in sorted(application_counts.items())],
        "recurring_rules": recurring,
        "overdue_reviews": overdue,
        "bottlenecks": bottlenecks,
        "project_summary": project_rows,
        "quality_trends": trends,
        "overdue_after_hours": overdue_after_hours,
        "generated_at": now.astimezone(timezone.utc).isoformat(),
        "disclaimer": "Portfolio intelligence covers only imported snapshots and reviewer sidecars. It is not a regulatory compliance score or authority acceptance prediction.",
    }


def render_portfolio_html(metrics):
    """Create a self-contained HTML portfolio overview."""
    import html
    esc = lambda value: html.escape(str(value if value is not None else ""))
    def table(headers, rows):
        head = "".join(f"<th>{esc(x)}</th>" for x in headers)
        body = "".join("<tr>" + "".join(f"<td>{esc(row.get(key, ''))}</td>" for key in headers) + "</tr>" for row in rows)
        if not body:
            body = "<tr><td colspan='20'>No data</td></tr>"
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>eCTD Portfolio Intelligence</title><style>body{font:15px Arial,sans-serif;max-width:1400px;margin:2rem auto;padding:0 1rem;color:#172033}table{border-collapse:collapse;width:100%;margin:1rem 0 2rem}th,td{text-align:left;padding:.6rem;border-bottom:1px solid #d8deea}th{background:#f3f5f8}section{margin:2rem 0}.metric{display:inline-block;padding:1rem;border:1px solid #d8deea;border-radius:8px;margin:.3rem}</style></head><body>""" + f"""
<h1>eCTD Portfolio Intelligence</h1><p>{esc(metrics.get('disclaimer'))}</p>
<div class="metric"><b>{int(metrics.get('project_count',0))}</b><br>Projects</div>
<div class="metric"><b>{int(metrics.get('submission_count',0))}</b><br>Projects with snapshots</div>
<div class="metric"><b>{int(metrics.get('latest_finding_count',0))}</b><br>Latest findings</div>
<div class="metric"><b>{len(metrics.get('overdue_reviews',[]))}</b><br>Overdue reviews</div>
<section><h2>Project comparison</h2>{table(['project','product','application','authority','snapshot_count','latest_findings','errors','warnings','open_reviews','latest_generated_at'],metrics.get('project_summary',[]))}</section>
<section><h2>Recurring validation rules</h2>{table(['rule_id','count'],metrics.get('recurring_rules',[]))}</section>
<section><h2>Overdue reviews</h2>{table(['project','product','application','authority','finding_id','rule_id','status','reviewer','age_hours'],metrics.get('overdue_reviews',[]))}</section>
<section><h2>Submission bottlenecks</h2>{table(['project','finding_id','rule_id','status','age_hours','authority'],metrics.get('bottlenecks',[]))}</section>
<section><h2>Quality trends</h2>{table(['project','product','application','authority','run','generated_at','total_findings','errors','warnings'],metrics.get('quality_trends',[]))}</section>
</body></html>"""


def write_portfolio_html(metrics, destination):
    from pathlib import Path
    path = Path(destination)
    path.write_text(render_portfolio_html(metrics), encoding="utf-8")
    return path
