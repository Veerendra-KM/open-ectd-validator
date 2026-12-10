"""Cross-submission portfolio intelligence built from local report snapshots and review sidecars."""

from collections import Counter
from datetime import datetime, timezone

from .lifecycle import build_lifecycle_metrics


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
    rule_counts = Counter()
    authority_counts = Counter()
    product_counts = Counter()
    application_counts = Counter()
    status_counts = Counter()
    overdue, bottlenecks = [], []
    project_rows, trends = [], []
    lifecycle_findings, lifecycle_timelines = [], []
    remediation_rows = []
    remediation_summary = {
        "plans": 0, "approved": 0, "verified": 0, "with_evidence": 0,
        "reproduced_after_action": 0, "not_reproduced_after_action": 0,
        "awaiting_post_action_snapshot": 0, "no_baseline_finding": 0,
    }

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
        resolution_store = project.get("resolutions") or {}
        decisions = resolution_store.get("resolutions", {})
        audit_events = resolution_store.get("audit_events", [])
        remediation_plans = resolution_store.get("remediation_plans", {})
        lifecycle = build_lifecycle_metrics(reports, project=project_id)
        for lifecycle_item in lifecycle["findings"]:
            evidence_ids = {
                entry.get("finding_id") for entry in lifecycle_item.get("evidence", [])
                if entry.get("finding_id")
            }
            for entry in lifecycle_item.get("evidence", []):
                finding_id = entry.get("finding_id")
                entry["review_decision"] = dict(decisions.get(finding_id, {
                    "status": "Open", "reviewer": "", "comment": "",
                    "resolution_note": "", "created_at": None,
                    "updated_at": None, "resolved_at": None,
                }))
            lifecycle_item["reviewer_history"] = [
                dict(event) for event in audit_events
                if event.get("finding_id") in evidence_ids
            ]
            lifecycle_item["reviewer_history"].sort(
                key=lambda event: str(event.get("occurred_at") or "")
            )
        lifecycle_findings.extend(dict(item, product=product, application=application, authority=authority) for item in lifecycle["findings"])
        lifecycle_timelines.extend(dict(row, project=project_id, product=product, application=application, authority=authority) for row in lifecycle["timeline"])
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

        report_findings_by_id = [
            {str(item.get("finding_id")) for item in report.get("findings", [])}
            for report in reports
        ]
        report_dates = [_time(report.get("generated_at")) for report in reports]
        for finding_id, plan in remediation_plans.items():
            created = _time(plan.get("created_at"))
            if created is None:
                pre_indices = []
                post_indices = []
            else:
                pre_indices = [i for i, stamp in enumerate(report_dates)
                               if stamp is not None and stamp <= created]
                post_indices = [i for i, stamp in enumerate(report_dates)
                                if stamp is not None and stamp > created]
            baseline_seen = any(finding_id in report_findings_by_id[i] for i in pre_indices)
            latest_post_seen = (
                finding_id in report_findings_by_id[post_indices[-1]]
                if post_indices else None
            )
            checks = plan.get("verification_steps", [])
            passed = sum(item.get("status") == "Pass" for item in checks)
            if latest_post_seen is True:
                outcome = "Reproduced after action"
            elif latest_post_seen is False and baseline_seen:
                outcome = "Not reproduced after action"
            elif latest_post_seen is False:
                outcome = "No baseline finding"
            else:
                outcome = "Awaiting post-action snapshot"
            row = {
                "project": project_id, "product": product, "application": application,
                "authority": authority, "finding_id": finding_id,
                "rule_id": plan.get("rule_id") or "",
                "plan_status": plan.get("status") or "Draft",
                "owner": plan.get("owner") or "Unassigned",
                "evidence_count": len(plan.get("evidence", [])),
                "verification_passed": passed, "verification_total": len(checks),
                "approved": bool((plan.get("approval") or {}).get("approved")),
                "approval_reviewer": (plan.get("approval") or {}).get("reviewer") or "",
                "created_at": plan.get("created_at"),
                "latest_post_action_snapshot": (
                    reports[post_indices[-1]].get("generated_at") if post_indices else None
                ),
                "baseline_seen": baseline_seen,
                "reproduced_after_action": latest_post_seen,
                "outcome": outcome,
            }
            remediation_rows.append(row)
            remediation_summary["plans"] += 1
            remediation_summary["approved"] += int(row["approved"])
            remediation_summary["verified"] += int(row["plan_status"] == "Verified")
            remediation_summary["with_evidence"] += int(row["evidence_count"] > 0)
            key = {
                "Reproduced after action": "reproduced_after_action",
                "Not reproduced after action": "not_reproduced_after_action",
                "Awaiting post-action snapshot": "awaiting_post_action_snapshot",
                "No baseline finding": "no_baseline_finding",
            }[outcome]
            remediation_summary[key] += 1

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
        "sequence_lifecycle": lifecycle_timelines,
        "finding_lifecycle": lifecycle_findings,
        "lifecycle_summary": {
            "tracked_findings": len(lifecycle_findings),
            "recurring_across_sequences": sum(x["state"] == "Recurring across sequences" for x in lifecycle_findings),
            "persistent_in_latest_snapshot": sum(x["state"] == "Persistent in latest snapshot" for x in lifecycle_findings),
            "not_reproduced_in_latest_snapshot": sum(x["state"] == "Not reproduced in latest snapshot" for x in lifecycle_findings),
            "observed_once": sum(x["state"] == "Observed once" for x in lifecycle_findings),
        },
        "lifecycle_interpretation": "Finding identity is correlated using rule ID, sequence-normalized path and message. A finding not reproduced in the latest snapshot is not proof of remediation, regulatory acceptance, or a shared underlying root cause.",
        "remediation_effectiveness": remediation_summary,
        "remediation_plans": sorted(remediation_rows, key=lambda row: (row["application"], row["project"], row["rule_id"])),
        "remediation_interpretation": "A post-action finding is compared with snapshots dated after the remediation plan was created. Not reproduced means only that the finding ID was absent from the latest imported post-action snapshot; it does not establish causation, full remediation, regulatory acceptance, or compliance.",
        "overdue_after_hours": overdue_after_hours,
        "generated_at": now.astimezone(timezone.utc).isoformat(),
        "disclaimer": "Portfolio intelligence covers only imported snapshots and reviewer sidecars. It is not a regulatory compliance score or authority acceptance prediction.",
    }


def render_portfolio_html(metrics):
    """Create a self-contained HTML portfolio overview."""
    import html

    def esc(value):
        return html.escape(str(value if value is not None else ""))

    def table(headers, rows):
        head = "".join(f"<th>{esc(header)}</th>" for header in headers)
        body = "".join(
            "<tr>" + "".join(f"<td>{esc(row.get(key, ''))}</td>" for key in headers) + "</tr>"
            for row in rows
        )
        empty_row = '<tr><td colspan="20">No data</td></tr>'
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body or empty_row}</tbody></table>"

    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>eCTD Portfolio Intelligence</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem;color:#222}
table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #ccc;padding:.45rem;text-align:left}th{background:#f2f2f2}
.metric{display:inline-block;border:1px solid #ddd;border-radius:.5rem;padding:1rem;margin:.25rem;min-width:10rem}
</style>
</head>
<body>
<h1>eCTD Portfolio Intelligence</h1>
<p>""" + esc(metrics.get("disclaimer")) + """</p>
<div class="metric"><b>""" + str(int(metrics.get("project_count", 0))) + """</b><br>Projects</div>
<div class="metric"><b>""" + str(int(metrics.get("submission_count", 0))) + """</b><br>Projects with snapshots</div>
<div class="metric"><b>""" + str(int(metrics.get("latest_finding_count", 0))) + """</b><br>Latest findings</div>
<div class="metric"><b>""" + str(len(metrics.get("overdue_reviews", []))) + """</b><br>Overdue reviews</div>
<section><h2>Project comparison</h2>""" + table(["project", "product", "application", "authority", "snapshot_count", "latest_findings", "errors", "warnings", "open_reviews", "latest_generated_at"], metrics.get("project_summary", [])) + """</section>
<section><h2>Recurring validation rules</h2>""" + table(["rule_id", "count"], metrics.get("recurring_rules", [])) + """</section>
<section><h2>Overdue reviews</h2>""" + table(["project", "product", "application", "authority", "finding_id", "rule_id", "status", "reviewer", "age_hours"], metrics.get("overdue_reviews", [])) + """</section>
<section><h2>Submission bottlenecks</h2>""" + table(["project", "finding_id", "rule_id", "status", "age_hours", "authority"], metrics.get("bottlenecks", [])) + """</section>
<section><h2>Quality trends</h2>""" + table(["project", "product", "application", "authority", "run", "generated_at", "total_findings", "errors", "warnings"], metrics.get("quality_trends", [])) + """</section>
<section><h2>Sequence lifecycle</h2>
<p>Tracked: """ + str(metrics.get("lifecycle_summary", {}).get("tracked_findings", 0)) + """ · Recurring across sequences: """ + str(metrics.get("lifecycle_summary", {}).get("recurring_across_sequences", 0)) + """ · Persistent in latest snapshot: """ + str(metrics.get("lifecycle_summary", {}).get("persistent_in_latest_snapshot", 0)) + """ · Not reproduced in latest snapshot: """ + str(metrics.get("lifecycle_summary", {}).get("not_reproduced_in_latest_snapshot", 0)) + """</p>
<p>""" + esc(metrics.get("lifecycle_interpretation")) + """</p>
""" + table(["project", "rule_id", "canonical_path", "observed_sequences", "snapshot_count", "occurrence_count", "state", "first_seen", "last_seen"], [{**x, "observed_sequences": ", ".join(x.get("observed_sequences", []))} for x in metrics.get("finding_lifecycle", [])]) + """</section>
<section><h2>Remediation effectiveness</h2>
<p>Plans: """ + str(metrics.get("remediation_effectiveness", {}).get("plans", 0)) + """ · Approved: """ + str(metrics.get("remediation_effectiveness", {}).get("approved", 0)) + """ · Reproduced after action: """ + str(metrics.get("remediation_effectiveness", {}).get("reproduced_after_action", 0)) + """ · Not reproduced after action: """ + str(metrics.get("remediation_effectiveness", {}).get("not_reproduced_after_action", 0)) + """ · Awaiting snapshot: """ + str(metrics.get("remediation_effectiveness", {}).get("awaiting_post_action_snapshot", 0)) + """</p>
<p>""" + esc(metrics.get("remediation_interpretation")) + """</p>
""" + table(["project", "product", "application", "authority", "finding_id", "rule_id", "plan_status", "owner", "evidence_count", "verification_passed", "verification_total", "approved", "outcome", "latest_post_action_snapshot"], metrics.get("remediation_plans", [])) + """</section>
<section><h2>Sequence timeline</h2>""" + table(["project", "run", "generated_at", "total_findings", "sequence_counts"], [{**x, "sequence_counts": ", ".join(str(s.get("sequence")) + ": " + str(s.get("count")) for s in x.get("sequence_counts", []))} for x in metrics.get("sequence_lifecycle", [])]) + """</section>
</body>
</html>"""


def write_portfolio_html(metrics, destination):
    from pathlib import Path

    path = Path(destination)
    path.write_text(render_portfolio_html(metrics), encoding="utf-8")
    return path
