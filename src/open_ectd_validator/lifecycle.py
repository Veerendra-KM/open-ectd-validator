"""Sequence-aware finding history across imported validation snapshots.

Finding identity is intentionally normalized across four-digit sequence folders so
the same rule/path/message can be followed as an application advances. This is
diagnostic correlation, not proof of common root cause or remediation.
"""
import hashlib
import json
import re
from collections import defaultdict


def _sequence_and_canonical_path(path):
    normalized = str(path or "").replace("\\", "/")
    parts = [part for part in normalized.split("/") if part and part != "."]
    sequence = next((part for part in parts if re.fullmatch(r"\d{4}", part)), "Unassigned")
    canonical = "/".join(part for part in parts if not re.fullmatch(r"\d{4}", part))
    return sequence, canonical


def _identity(finding):
    _, canonical_path = _sequence_and_canonical_path(finding.get("path"))
    payload = {
        "rule_id": str(finding.get("rule_id") or "Unknown"),
        "path": canonical_path,
        "message": re.sub(r"\s+", " ", str(finding.get("message") or "")).strip(),
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:20]
    return digest


def build_lifecycle_metrics(reports, *, project=""):
    """Track normalized findings and sequence counts across chronological reports."""
    ordered = sorted(
        enumerate(reports or []),
        key=lambda pair: (str(pair[1].get("generated_at") or ""), pair[0]),
    )
    tracked = defaultdict(lambda: {
        "rule_id": "Unknown", "canonical_path": "", "message": "",
        "sequences": set(), "snapshots": set(), "occurrences": 0, "evidence": [],
        "first_seen": "", "last_seen": "",
    })
    timeline = []
    latest_keys = set()

    for run_number, (_, report) in enumerate(ordered, start=1):
        generated_at = str(report.get("generated_at") or "")
        sequence_counts = defaultdict(int)
        present_this_run = set()
        for finding in report.get("findings", []):
            key = _identity(finding)
            sequence, canonical_path = _sequence_and_canonical_path(finding.get("path"))
            present_this_run.add(key)
            item = tracked[key]
            item["rule_id"] = str(finding.get("rule_id") or "Unknown")
            item["canonical_path"] = canonical_path
            item["message"] = str(finding.get("message") or "")
            item["sequences"].add(sequence)
            item["snapshots"].add(run_number)
            item["occurrences"] += 1
            item["evidence"].append({
                "run": run_number,
                "generated_at": generated_at,
                "finding_id": finding.get("finding_id"),
                "path": finding.get("path"),
                "severity": finding.get("severity"),
                "line": finding.get("line"),
                "column": finding.get("column"),
                "source": finding.get("source"),
                "technical_detail": finding.get("technical_detail"),
                "recommendation": finding.get("recommendation"),
                "message": finding.get("message"),
                "report_snapshot_path": report.get("_portfolio_snapshot_path"),
                "report_snapshot_id": report.get("_portfolio_snapshot_id"),
            })
            if not item["first_seen"]:
                item["first_seen"] = generated_at
            item["last_seen"] = generated_at
            sequence_counts[sequence] += 1
        if run_number == len(ordered):
            latest_keys = present_this_run
        timeline.append({
            "run": run_number,
            "generated_at": generated_at,
            "total_findings": len(report.get("findings", [])),
            "sequence_counts": [
                {"sequence": seq, "count": count}
                for seq, count in sorted(sequence_counts.items())
            ],
        })

    items = []
    for key, item in tracked.items():
        sequences = sorted(item["sequences"], key=lambda value: (value == "Unassigned", value))
        seen_in_latest = key in latest_keys
        if len(sequences) > 1:
            state = "Recurring across sequences"
        elif seen_in_latest and len(item["snapshots"]) > 1:
            state = "Persistent in latest snapshot"
        elif not seen_in_latest and len(ordered) > 1:
            state = "Not reproduced in latest snapshot"
        else:
            state = "Observed once"
        items.append({
            "lifecycle_id": key,
            "project": project,
            "rule_id": item["rule_id"],
            "canonical_path": item["canonical_path"],
            "message": item["message"],
            "first_seen": item["first_seen"],
            "last_seen": item["last_seen"],
            "observed_sequences": sequences,
            "snapshot_count": len(item["snapshots"]),
            "occurrence_count": item["occurrences"],
            "evidence": item["evidence"],
            "present_in_latest_snapshot": seen_in_latest,
            "state": state,
        })
    items.sort(key=lambda row: (
        row["state"] != "Recurring across sequences",
        row["state"] != "Persistent in latest snapshot",
        row["rule_id"], row["canonical_path"],
    ))
    return {
        "timeline": timeline,
        "findings": items,
        "summary": {
            "tracked_findings": len(items),
            "recurring_across_sequences": sum(x["state"] == "Recurring across sequences" for x in items),
            "persistent_in_latest_snapshot": sum(x["state"] == "Persistent in latest snapshot" for x in items),
            "not_reproduced_in_latest_snapshot": sum(x["state"] == "Not reproduced in latest snapshot" for x in items),
            "observed_once": sum(x["state"] == "Observed once" for x in items),
        },
        "interpretation": (
            "Finding identity is correlated using rule ID, sequence-normalized path and message. "
            "A finding not reproduced in the latest snapshot is not proof of remediation, "
            "regulatory acceptance, or a shared underlying root cause."
        ),
    }
