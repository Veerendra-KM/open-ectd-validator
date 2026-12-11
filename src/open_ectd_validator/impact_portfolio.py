"""Portfolio-level analytics for regulatory impact review decisions."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import json


ACTIVE_STATUSES = {"Pending", "In Review", "Deferred", "Needs More Information"}
TERMINAL_STATUSES = {"Confirmed", "Rejected"}


def _parse_timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def build_impact_portfolio_metrics(store, *, as_of=None, overdue_hours=72):
    """Aggregate review workload and decisions without inferring regulatory risk."""
    reviews = list(store.get("reviews", []))
    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    statuses = Counter(item.get("status", "Unknown") for item in reviews)
    applications = defaultdict(lambda: {
        "project_id": "", "product": "", "application": "", "authority": "",
        "total": 0, "by_status": Counter(), "modules": Counter(),
        "owners": Counter(), "overdue": 0,
    })
    modules, owners = Counter(), Counter()
    overdue_items = []
    for item in reviews:
        key = (
            item.get("project_id", "Unassigned"),
            item.get("product", "Unspecified"),
            item.get("application", "Unspecified"),
            item.get("authority", "Unspecified"),
        )
        group = applications[key]
        group.update(dict(zip(("project_id", "product", "application", "authority"), key)))
        status = item.get("status", "Unknown")
        module_id = (item.get("candidate_impact") or {}).get("module_id", "Unmapped")
        owner = (item.get("owner") or "").strip() or "Unassigned"
        group["total"] += 1
        group["by_status"][status] += 1
        group["modules"][module_id] += 1
        group["owners"][owner] += 1
        modules[module_id] += 1
        owners[owner] += 1
        created = _parse_timestamp(item.get("created_at"))
        is_overdue = bool(
            status in ACTIVE_STATUSES and created
            and now - created > timedelta(hours=overdue_hours)
        )
        if is_overdue:
            group["overdue"] += 1
            overdue_items.append({
                "review_id": item.get("review_id"),
                "project_id": key[0], "product": key[1], "application": key[2],
                "authority": key[3], "module_id": module_id, "owner": owner,
                "status": status, "created_at": item.get("created_at"),
                "age_hours": round((now - created).total_seconds() / 3600, 1),
            })
    application_rows = []
    for group in applications.values():
        group["by_status"] = dict(group["by_status"])
        group["modules"] = dict(group["modules"])
        group["owners"] = dict(group["owners"])
        application_rows.append(group)
    application_rows.sort(key=lambda row: (
        row["project_id"], row["application"], row["authority"]
    ))
    audit = list(store.get("audit_events", []))
    decisions = [event for event in audit if event.get("event_type") == "impact_review_updated"
                 and any(v.get("new") in TERMINAL_STATUSES
                         for v in (event.get("changes") or {}).values())]
    return {
        "total_reviews": len(reviews),
        "by_status": dict(statuses),
        "active_reviews": sum(statuses.get(value, 0) for value in ACTIVE_STATUSES),
        "confirmed": statuses.get("Confirmed", 0),
        "rejected": statuses.get("Rejected", 0),
        "overdue_count": len(overdue_items),
        "overdue_threshold_hours": overdue_hours,
        "applications": application_rows,
        "module_distribution": dict(sorted(modules.items())),
        "owner_workload": dict(sorted(owners.items())),
        "overdue_reviews": sorted(overdue_items, key=lambda row: -row["age_hours"]),
        "audit_event_count": len(audit),
        "decision_event_count": len(decisions),
        "limitations": [
            "Overdue is an operational age indicator based on created_at and the configured threshold, not a regulatory deadline.",
            "Confirmed and Rejected are reviewer-recorded decisions, not authority determinations.",
            "Owner counts measure assigned workload, not performance or quality.",
            "Portfolio totals include only records present in this local registry.",
        ],
    }


def filter_impact_reviews(store, *, project_id=None, authority=None, status=None, owner=None):
    """Return registry review records matching exact user-selected dimensions."""
    result = []
    for item in store.get("reviews", []):
        if project_id and project_id != "All projects" and item.get("project_id") != project_id:
            continue
        if authority and authority != "All authorities" and item.get("authority") != authority:
            continue
        if status and status != "All statuses" and item.get("status") != status:
            continue
        assigned = (item.get("owner") or "").strip() or "Unassigned"
        if owner and owner != "All owners" and assigned != owner:
            continue
        result.append(item)
    return result


def render_impact_portfolio_html(metrics, reviews):
    """Render a self-contained, escaped portfolio report."""
    rows = []
    for item in reviews:
        candidate = item.get("candidate_impact") or {}
        rows.append("<tr>" + "".join(
            f"<td>{escape(str(value if value is not None else ''))}</td>"
            for value in (
                item.get("project_id"), item.get("product"), item.get("application"),
                item.get("authority"), candidate.get("module_id"),
                ", ".join(candidate.get("candidate_sections", [])),
                item.get("status"), item.get("owner"), item.get("reviewer"),
            )
        ) + "</tr>")
    headers = ("Project", "Product", "Application", "Authority", "Module",
               "Candidate sections", "Status", "Owner", "Reviewer")
    status_rows = "".join(
        f"<tr><td>{escape(str(key))}</td><td>{int(value)}</td></tr>"
        for key, value in sorted(metrics.get("by_status", {}).items())
    )
    overdue = "".join(
        f"<li>{escape(str(row['application']))} · {escape(str(row['module_id']))} · "
        f"{escape(str(row['owner']))} · {row['age_hours']} hours</li>"
        for row in metrics.get("overdue_reviews", [])
    ) or "<li>No records exceed the configured operational age threshold.</li>"
    limitations = "".join(f"<li>{escape(value)}</li>" for value in metrics.get("limitations", []))
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>Regulatory Impact Portfolio</title>"
        "<style>body{font:14px system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem}"
        "table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #ccd2da;"
        "padding:.5rem;text-align:left}th{background:#eef1f5}.kpi{display:inline-block;"
        "padding:.8rem 1rem;margin:.25rem;background:#f3f5f8;border-radius:8px}</style>"
        "<h1>Regulatory Impact Portfolio Dashboard</h1>"
        f"<p>Review records: {metrics.get('total_reviews', 0)} · Active: {metrics.get('active_reviews', 0)}"
        f" · Confirmed: {metrics.get('confirmed', 0)} · Rejected: {metrics.get('rejected', 0)}"
        f" · Overdue by configured age: {metrics.get('overdue_count', 0)}</p>"
        "<h2>Status distribution</h2><table><tr><th>Status</th><th>Count</th></tr>"
        + status_rows + "</table><h2>Review portfolio</h2><table><thead><tr>"
        + "".join(f"<th>{escape(header)}</th>" for header in headers)
        + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        "<h2>Operationally aged active reviews</h2><ul>" + overdue
        + "</ul><h2>Interpretation limits</h2><ul>" + limitations + "</ul></html>"
    )


def write_impact_portfolio_html(metrics, reviews, destination):
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_impact_portfolio_html(metrics, reviews), encoding="utf-8")
    return path
