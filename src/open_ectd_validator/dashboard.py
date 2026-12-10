"""Operational metrics for the visual validation intelligence workspace."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median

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
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def calculate_quality_score(findings, config=None):
    """Calculate a configurable operational indicator, never a compliance score."""
    settings = {**DEFAULT_SCORE_CONFIG, **(config or {})}
    weights = {**DEFAULT_SCORE_CONFIG["severity_weights"], **settings.get("severity_weights", {})}
    multipliers = {**DEFAULT_SCORE_CONFIG["status_multipliers"], **settings.get("status_multipliers", {})}
    maximum = float(settings.get("maximum_score", 100.0))
    minimum = float(settings.get("minimum_score", 0.0))
    penalty = sum(
        float(weights.get(item.get("severity", "INFO"), 0.0))
        * float(multipliers.get((item.get("review") or {}).get("status", "Open"), 1.0))
        for item in findings
    )
    score = max(minimum, min(maximum, maximum - penalty))
    return {
        "score": round(score, 1), "penalty": round(penalty, 2),
        "label": "Operational indicator",
        "method": "maximum score - Σ(severity weight × review-status multiplier), clamped to configured bounds",
        "configuration": {"severity_weights": weights, "status_multipliers": multipliers},
        "disclaimer": "Not a regulatory compliance score, validation pass/fail, or authority acceptance prediction.",
    }


def _analytics(report):
    from .analytics import build_quality_analytics
    stored = report.get("quality_analytics") or {}
    return stored if stored.get("by_sequence_and_module") is not None else build_quality_analytics(report.get("findings", []))


def build_dashboard_metrics(reports, store=None, score_config=None):
    """Aggregate snapshots, heatmap, reviewer performance, rule frequency and turnaround."""
    snapshots = sorted(reports, key=lambda item: item.get("generated_at", ""))
    latest = snapshots[-1] if snapshots else {"summary": {}, "findings": []}
    findings = latest.get("findings", [])
    decisions = (store or {}).get("resolutions", {})
    status_counts = Counter()
    reviewers = defaultdict(lambda: {"assigned": 0, "resolved": 0, "hours": [], "open": 0})
    turnaround = defaultdict(list)
    normalized = []
    for finding in findings:
        review = dict(decisions.get(finding.get("finding_id"), finding.get("review", {})) or {})
        review.setdefault("status", "Open")
        review.setdefault("reviewer", "")
        normalized.append({**finding, "review": review})
        status = review["status"]
        status_counts[status] += 1
        reviewer_name = (review.get("reviewer") or "").strip() or "Unassigned"
        entry = reviewers[reviewer_name]
        entry["assigned"] += 1
        if status in {"Resolved", "Accepted"}:
            entry["resolved"] += 1
            start, end = _parse_time(review.get("created_at")), _parse_time(review.get("resolved_at"))
            if start and end:
                hours = max(0.0, (end - start).total_seconds() / 3600)
                entry["hours"].append(hours)
                turnaround[status].append(hours)
        else:
            entry["open"] += 1

    rules = Counter(item.get("rule_id", "Unknown") for item in findings)
    analytics = _analytics(latest)
    module_counts = Counter({item["module"]: item["count"] for item in analytics.get("by_module", [])})
    matrix = analytics.get("by_sequence_and_module", [])
    heatmap = [
        {"sequence": item["sequence"], "module": item["module"], "count": item["count"]}
        for item in matrix
    ]
    sequence_trend = []
    for index, report in enumerate(snapshots, start=1):
        data = _analytics(report)
        findings_by_sequence = defaultdict(Counter)
        for finding in report.get("findings", []):
            from .analytics import locate_finding
            location = locate_finding(finding.get("path"))
            findings_by_sequence[location["sequence"]][finding.get("severity", "UNKNOWN")] += 1
        timestamp = report.get("generated_at", "")
        for item in data.get("by_sequence", []):
            seq = item["sequence"]
            severities = findings_by_sequence[seq]
            sequence_trend.append({
                "run": index, "generated_at": timestamp, "sequence": seq,
                "count": item["count"], "errors": severities.get("ERROR", 0),
                "warnings": severities.get("WARNING", 0), "information": severities.get("INFO", 0),
            })

    workload, performance = [], []
    for name, values in sorted(reviewers.items()):
        hours = values["hours"]
        average = round(sum(hours) / len(hours), 1) if hours else None
        rate = round(100 * values["resolved"] / values["assigned"], 1) if values["assigned"] else 0.0
        workload.append({
            "reviewer": name, "assigned": values["assigned"], "resolved": values["resolved"],
            "avg_turnaround_hours": average if average is not None else "n/a",
        })
        performance.append({
            "reviewer": name, "assigned": values["assigned"], "resolved": values["resolved"],
            "open": values["open"], "resolution_rate_pct": rate,
            "avg_turnaround_hours": average,
            "median_turnaround_hours": round(median(hours), 1) if hours else None,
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
            "errors": summary.get("errors", sum(x.get("severity") == "ERROR" for x in findings)),
            "warnings": summary.get("warnings", sum(x.get("severity") == "WARNING" for x in findings)),
            "information": summary.get("information", sum(x.get("severity") == "INFO" for x in findings)),
        },
        "review_status": {status: status_counts.get(status, 0) for status in ("Open", "In Review", "Resolved", "Accepted")},
        "by_module": [{"module": key, "count": value} for key, value in sorted(module_counts.items())],
        "top_rules": [{"rule_id": key, "count": value} for key, value in rules.most_common(10)],
        "sequence_trend": sequence_trend,
        "module_heatmap": heatmap,
        "reviewer_workload": workload,
        "reviewer_performance": performance,
        "turnaround": turnaround_rows,
        "quality_score": calculate_quality_score(normalized, score_config),
        "generated_at": latest.get("generated_at"),
        "disclaimer": "Analytics describe only findings produced by selected implemented checks.",
    }
