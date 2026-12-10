"""Operational dashboard metrics and transparent score calculation."""

from collections import Counter, defaultdict
from datetime import datetime

DEFAULT_SCORE_CONFIG = {
    "severity_weights": {"ERROR": 5.0, "WARNING": 2.0, "INFO": 0.25},
    "status_multipliers": {"Open": 1.0, "In Review": 0.75, "Resolved": 0.25, "Accepted": 0.5},
    "maximum_score": 100.0,
    "minimum_score": 0.0,
}


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed
    except (TypeError, ValueError):
        return None


def calculate_quality_score(findings, config=None):
    """Calculate a configurable operational score, never a compliance score."""
    settings = {**DEFAULT_SCORE_CONFIG, **(config or {})}
    weights = {**DEFAULT_SCORE_CONFIG["severity_weights"], **settings.get("severity_weights", {})}
    multipliers = {**DEFAULT_SCORE_CONFIG["status_multipliers"], **settings.get("status_multipliers", {})}
    penalty = 0.0
    for finding in findings:
        review = finding.get("review") or {}
        severity = finding.get("severity", "INFO")
        status = review.get("status", "Open")
        penalty += float(weights.get(severity, 0.0)) * float(multipliers.get(status, 1.0))
    score = max(float(settings.get("minimum_score", 0.0)),
                min(float(settings.get("maximum_score", 100.0)),
                    float(settings.get("maximum_score", 100.0)) - penalty))
    return {
        "score": round(score, 1),
        "penalty": round(penalty, 2),
        "label": "Operational indicator",
        "method": "100 - Σ(severity weight × review-status multiplier), clamped to 0–100",
        "configuration": {"severity_weights": weights, "status_multipliers": multipliers},
        "disclaimer": "Not a regulatory compliance score or authority acceptance prediction.",
    }


def build_dashboard_metrics(reports, store=None, score_config=None):
    """Aggregate snapshots, reviewer decisions, rule frequency and turnaround."""
    snapshots = sorted(reports, key=lambda item: item.get("generated_at", ""))
    latest = snapshots[-1] if snapshots else {"summary": {}, "findings": []}
    findings = latest.get("findings", [])
    decisions = (store or {}).get("resolutions", {})
    status_counts = Counter()
    reviewer = defaultdict(lambda: {"assigned": 0, "resolved": 0, "hours": []})
    turnaround = defaultdict(list)
    for finding in findings:
        finding_id = finding.get("finding_id")
        review = decisions.get(finding_id, finding.get("review", {})) or {}
        status = review.get("status", "Open")
        status_counts[status] += 1
        name = (review.get("reviewer") or "").strip() or "Unassigned"
        reviewer[name]["assigned"] += 1
        if status in {"Resolved", "Accepted"}:
            reviewer[name]["resolved"] += 1
        start = _parse_time(review.get("created_at"))
        end = _parse_time(review.get("resolved_at"))
        if start and end:
            hours = max(0.0, (end - start).total_seconds() / 3600)
            reviewer[name]["hours"].append(hours)
            turnaround[status].append(hours)

    rules = Counter()
    modules = Counter()
    for finding in findings:
        rules[finding.get("rule_id", "Unknown")] += 1
        for item in latest.get("quality_analytics", {}).get("by_module", []):
            modules[item["module"]] = item["count"]
    if not modules:
        from .analytics import build_quality_analytics
        modules.update({item["module"]: item["count"] for item in build_quality_analytics(findings)["by_module"]})

    sequence_trend = []
    for index, report in enumerate(snapshots, start=1):
        counts = Counter()
        for item in report.get("quality_analytics", {}).get("by_sequence", []):
            counts[item["sequence"]] = item["count"]
        if not counts:
            from .analytics import build_quality_analytics
            counts.update({item["sequence"]: item["count"] for item in build_quality_analytics(report.get("findings", []))["by_sequence"]})
        for sequence, count in sorted(counts.items()):
            sequence_trend.append({"run": index, "sequence": sequence, "count": count})

    workload = []
    for name, values in sorted(reviewer.items()):
        hours = values["hours"]
        workload.append({
            "reviewer": name, "assigned": values["assigned"], "resolved": values["resolved"],
            "avg_turnaround_hours": round(sum(hours) / len(hours), 1) if hours else "n/a",
        })
    turnaround_rows = [
        {"status": status, "count": len(hours), "avg_hours": round(sum(hours) / len(hours), 1)}
        for status, hours in sorted(turnaround.items())
    ]
    summary = latest.get("summary", {})
    return {
        "run_count": len(snapshots),
        "latest": {
            "total_findings": summary.get("total_findings", len(findings)),
            "errors": summary.get("errors", 0), "warnings": summary.get("warnings", 0),
            "information": summary.get("information", 0),
        },
        "review_status": {status: status_counts.get(status, 0) for status in ("Open", "In Review", "Resolved", "Accepted")},
        "by_module": [{"module": key, "count": value} for key, value in sorted(modules.items())],
        "top_rules": [{"rule_id": key, "count": value} for key, value in rules.most_common(10)],
        "sequence_trend": sequence_trend,
        "reviewer_workload": workload,
        "turnaround": turnaround_rows,
        "quality_score": calculate_quality_score(findings, score_config),
    }
