"""Analytics projections for ICH sequence-history reconstruction.

This module transforms sequence_history output into presentation-ready,
document-level timelines, replacement chains and before/after state changes.
It does not reinterpret lifecycle operations or infer regulatory acceptability.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any


def build_document_history_metrics(history: dict[str, Any]) -> dict[str, Any]:
    """Build document timelines and event-by-event active-state comparisons."""
    events = history.get("events", [])
    timelines: dict[str, list[dict[str, Any]]] = defaultdict(list)
    replacement_chains: dict[str, list[dict[str, Any]]] = defaultdict(list)
    active_paths: dict[str, set[str]] = defaultdict(set)
    comparisons: list[dict[str, Any]] = []

    for event_index, event in enumerate(events, start=1):
        document_id = event.get("document_id")
        operation = str(event.get("operation", "")).lower()
        href = event.get("href")
        target = event.get("resolved_target")
        status = event.get("status")
        if document_id:
            timeline_event = {
                "document_id": document_id,
                "step": len(timelines[document_id]) + 1,
                "event_index": event_index,
                "sequence": event.get("sequence"),
                "operation": operation,
                "status": status,
                "href": href,
                "modified_file": event.get("modified_file"),
                "resolved_target": target,
                "leaf_id": event.get("leaf_id"),
            }
            timelines[document_id].append(timeline_event)

        if status not in {"added", "appended", "replaced", "deleted"} or not document_id:
            continue

        before = sorted(active_paths[document_id])
        if operation == "new" and href:
            active_paths[document_id].add(href)
        elif operation == "replace" and href and target:
            active_paths[document_id].discard(target)
            active_paths[document_id].add(href)
            replacement_chains[document_id].append({
                "chain_step": len(replacement_chains[document_id]) + 1,
                "event_index": event_index,
                "sequence": event.get("sequence"),
                "from_href": target,
                "to_href": href,
                "leaf_id": event.get("leaf_id"),
                "status": status,
            })
        elif operation == "append" and href:
            if target:
                active_paths[document_id].add(target)
            active_paths[document_id].add(href)
        elif operation == "delete" and target:
            active_paths[document_id].discard(target)

        after = sorted(active_paths[document_id])
        comparisons.append({
            "event_index": event_index,
            "document_id": document_id,
            "sequence": event.get("sequence"),
            "operation": operation,
            "before_state": before,
            "after_state": after,
            "added_paths": sorted(set(after) - set(before)),
            "removed_paths": sorted(set(before) - set(after)),
            "active_path_count_before": len(before),
            "active_path_count_after": len(after),
        })

    timeline_rows = [
        {"document_id": document_id, "events": rows,
         "event_count": len(rows),
         "first_sequence": rows[0].get("sequence"),
         "last_sequence": rows[-1].get("sequence")}
        for document_id, rows in sorted(timelines.items())
    ]
    chain_rows = [
        {"document_id": document_id, "steps": steps,
         "replacement_count": len(steps),
         "current_path": steps[-1]["to_href"]}
        for document_id, steps in sorted(replacement_chains.items())
    ]
    return {
        "document_timelines": timeline_rows,
        "replacement_chains": chain_rows,
        "state_comparisons": comparisons,
        "summary": {
            "tracked_documents": len(timeline_rows),
            "documents_with_replacements": len(chain_rows),
            "replacement_events": sum(row["replacement_count"] for row in chain_rows),
            "state_transitions": len(comparisons),
        },
        "interpretation": (
            "Before/after states are reconstructed from processed lifecycle events. "
            "They describe package references, not document content equivalence, "
            "regulatory acceptance, or proof of successful remediation."
        ),
    }
