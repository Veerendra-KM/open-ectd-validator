"""ICH eCTD v3.2.2 sequence-history reconstruction.

The engine is deliberately conservative: it uses exact normalized document
references, records unresolved operations, and never guesses a target from a
basename alone. It does not implement v4.0 Context of Use semantics.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any
import json
import re

from lxml import etree

_XLINK = "http://www.w3.org/1999/xlink"
_SEQUENCE = re.compile(r"^\d{4}$")
_ALLOWED = {"new", "replace", "append", "delete"}


def _parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False,
    )


def _safe_relative(value: str | None) -> str | None:
    """Normalize a package-relative reference, rejecting absolute/traversal paths."""
    if value is None or not str(value).strip():
        return None
    raw = str(value).replace("\\", "/").strip()
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    parts = []
    for part in raw.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            return None
        parts.append(part)
    return "/".join(parts) if parts else None


def _canonical_reference(value: str) -> str:
    """Remove a leading four-digit sequence component from a reference."""
    parts = [part for part in value.split("/") if part]
    if parts and _SEQUENCE.fullmatch(parts[0]):
        parts = parts[1:]
    return "/".join(parts)


def _resolve_modified_file_leaf(
    raw_reference: str,
    current_sequence: str,
    current_folder: Path,
    submission_root: Path,
) -> tuple[str | None, str | None]:
    """Resolve the v3.2.2 modified-file index.xml#leaf-id form safely."""
    from urllib.parse import unquote, urlsplit

    parsed = urlsplit(raw_reference)
    if parsed.scheme or parsed.netloc or not parsed.path or not parsed.fragment:
        return None, "invalid_modified_file_index_reference"
    raw_path = unquote(parsed.path).replace("\\", "/")
    if raw_path.startswith("/") or re.match(r"^[A-Za-z]:", raw_path):
        return None, "unsafe_modified_file_index_reference"

    candidate = current_folder / Path(raw_path)
    cursor = current_folder
    for part in Path(raw_path).parts:
        if part in {"", "."}:
            continue
        cursor = cursor / part
        if cursor.is_symlink():
            return None, "unsafe_modified_file_index_reference"
    target_index = candidate.resolve()
    try:
        target_index.relative_to(submission_root.resolve())
    except ValueError:
        return None, "unsafe_modified_file_index_reference"
    target_sequence = target_index.parent.name
    if (target_index.name.lower() != "index.xml"
            or not _SEQUENCE.fullmatch(target_sequence)
            or int(target_sequence) >= int(current_sequence)
            or not target_index.is_file()):
        return None, "invalid_modified_file_index_reference"
    try:
        target_document = etree.parse(str(target_index), _parser())
    except (OSError, etree.XMLSyntaxError):
        return None, "unreadable_modified_file_index_reference"

    matches = [
        leaf for leaf in target_document.xpath("//*[local-name()='leaf']")
        if (leaf.get("ID") or leaf.get("id")) == unquote(parsed.fragment)
    ]
    if len(matches) != 1:
        return None, (
            "ambiguous_modified_file_index_reference"
            if matches else "unresolved_modified_file_index_reference"
        )
    href = _safe_relative(
        matches[0].get(f"{{{_XLINK}}}href") or matches[0].get("href")
    )
    return (
        f"{target_sequence}/{href}" if href else None,
        None if href else "target_leaf_has_no_href",
    )


def _sequence_directories(root: Path) -> list[tuple[str, Path]]:
    return sorted(
        ((path.name, path) for path in root.iterdir()
         if path.is_dir() and not path.is_symlink()
         and _SEQUENCE.fullmatch(path.name)),
        key=lambda item: int(item[0]),
    )


def build_sequence_history(submission_root: str | Path, *,
                           ectd_version: str = "3.2.2") -> dict[str, Any]:
    """Reconstruct active document state from all four-digit sequence indexes.

    New adds a document. Replace retires the referenced prior document and
    introduces the new href. Append retains the referenced document and adds
    the appended document. Delete retires the referenced document. Missing
    operation is interpreted as New, matching the v3.2.2 default convention.
    """
    if ectd_version != "3.2.2":
        raise ValueError(
            f"Sequence-history semantics are not registered for eCTD {ectd_version}."
        )
    root = Path(submission_root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    active: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    sequence_summaries = []
    operation_counts: Counter[str] = Counter()

    for sequence, folder in _sequence_directories(root):
        index_path = folder / "index.xml"
        index_present = index_path.is_file() and not index_path.is_symlink()
        summary = {"sequence": sequence, "index_present": index_present,
                   "leaf_count": 0, "operations": {}}
        if not index_present:
            issues.append({
                "code": "SEQUENCE_INDEX_MISSING", "severity": "ERROR",
                "sequence": sequence, "path": f"{sequence}/index.xml",
                "message": "Sequence has no index.xml; its document history cannot be reconstructed.",
            })
            sequence_summaries.append(summary)
            continue
        try:
            document = etree.parse(str(index_path), _parser())
        except (OSError, etree.XMLSyntaxError) as exc:
            issues.append({
                "code": "SEQUENCE_INDEX_UNREADABLE", "severity": "ERROR",
                "sequence": sequence, "path": f"{sequence}/index.xml",
                "message": "Sequence index could not be parsed safely.",
                "detail": str(exc),
            })
            sequence_summaries.append(summary)
            continue

        leaves = document.xpath("//*[local-name()='leaf']")
        summary["leaf_count"] = len(leaves)
        counts: Counter[str] = Counter()
        for ordinal, leaf in enumerate(leaves, start=1):
            raw_operation = leaf.get("operation")
            operation = (raw_operation or "New").strip().lower()
            counts[operation] += 1
            operation_counts[operation] += 1
            raw_href = leaf.get(f"{{{_XLINK}}}href") or leaf.get("href")
            href = _safe_relative(raw_href)
            raw_target = leaf.get("modified-file")
            target = _safe_relative(raw_target)
            leaf_id = leaf.get("ID") or leaf.get("id")
            event = {
                "sequence": sequence, "ordinal": ordinal, "leaf_id": leaf_id,
                "operation": operation, "href": raw_href,
                "modified_file": raw_target, "resolved_target": None,
                "status": "processed", "document_id": None,
                "title": leaf.get("title"),
            }

            if operation not in _ALLOWED:
                event["status"] = "unsupported_operation"
                issues.append({
                    "code": "UNSUPPORTED_LIFECYCLE_OPERATION", "severity": "ERROR",
                    "sequence": sequence, "leaf_id": leaf_id,
                    "message": f"Unsupported lifecycle operation: {operation}.",
                })
                events.append(event)
                continue

            if operation in {"new", "replace", "append"} and not href:
                event["status"] = "invalid_href"
                issues.append({
                    "code": "INVALID_OR_MISSING_HREF", "severity": "ERROR",
                    "sequence": sequence, "leaf_id": leaf_id,
                    "message": "A document-creating operation has a missing, absolute, or traversal href.",
                })
                events.append(event)
                continue

            # A leaf must not overwrite another currently active document path.
            # This is checked before retiring a Replace target so a collision
            # cannot partially mutate the reconstructed state.
            active_key = f"{sequence}/{href}" if href else None
            if operation in {"new", "replace", "append"} and active_key in active:
                issues.append({
                    "code": "DUPLICATE_ACTIVE_DOCUMENT_REFERENCE", "severity": "ERROR",
                    "sequence": sequence, "leaf_id": leaf_id, "href": href,
                    "message": "A document-creating lifecycle operation reuses a path already active in this sequence.",
                })
                event["status"] = "duplicate_active_href"
                events.append(event)
                continue

            resolved_document = None
            if operation in {"replace", "append", "delete"}:
                target_resolution_issue = None
                index_leaf_reference = bool(raw_target and "#" in raw_target)
                if index_leaf_reference:
                    target, target_resolution_issue = _resolve_modified_file_leaf(
                        raw_target, sequence, folder, root
                    )
                    if target is None:
                        event["status"] = "unresolved_modified_file"
                        issues.append({
                            "code": "MODIFIED_FILE_UNRESOLVED", "severity": "WARNING",
                            "sequence": sequence, "leaf_id": leaf_id,
                            "modified_file": raw_target,
                            "detail_code": target_resolution_issue,
                            "message": "modified-file does not resolve to one valid leaf in an earlier sequence index.",
                        })
                        events.append(event)
                        continue
                    candidates = [target] if target in active else []
                    canonical_target = (
                        active[target]["canonical_path"] if target in active else ""
                    )
                else:
                    target = _safe_relative(raw_target)
                    if not target:
                        event["status"] = "missing_modified_file"
                        issues.append({
                            "code": "MODIFIED_FILE_MISSING_OR_UNSAFE", "severity": "ERROR",
                            "sequence": sequence, "leaf_id": leaf_id,
                            "message": f"{operation.title()} operation has no safe modified-file reference.",
                        })
                        events.append(event)
                        continue
                    canonical_target = _canonical_reference(target)
                    candidates = [
                        key for key, item in active.items()
                        if item["href"] == target
                        or item["canonical_path"] == canonical_target
                    ]
                    candidates = sorted(set(candidates))
                    # A basename collision is evidence of ambiguity, never a safe
                    # basis for selecting one document.
                    basename_matches = [
                        key for key, item in active.items()
                        if item["canonical_path"].endswith("/" + canonical_target)
                    ]
                    if len(basename_matches) > 1:
                        candidates = sorted(set(basename_matches))
                if len(candidates) != 1:
                    event["status"] = (
                        "ambiguous_modified_file" if candidates
                        else "unresolved_modified_file"
                    )
                    issues.append({
                        "code": "MODIFIED_FILE_AMBIGUOUS" if candidates else "MODIFIED_FILE_UNRESOLVED",
                        "severity": "WARNING", "sequence": sequence,
                        "leaf_id": leaf_id, "modified_file": raw_target,
                        "candidate_documents": candidates,
                        "message": (
                            "Modified-file reference matches multiple active documents."
                            if candidates else
                            "Modified-file reference does not match an active document in prior sequence history."
                        ),
                    })
                    events.append(event)
                    continue
                resolved = candidates[0]
                event["resolved_target"] = active[resolved]["href"]
                event["resolved_package_path"] = resolved
                resolved_document = active[resolved]
                event["document_id"] = resolved_document["document_id"]

                if operation in {"replace", "delete"}:
                    retired = active.pop(resolved)
                    retired["retired_in_sequence"] = sequence
                    retired["retired_by_operation"] = operation
                    retired["retired_by_href"] = href
                    if operation == "replace":
                        retired["superseded_by"] = href
                # Append deliberately retains the target in active state.

            if operation == "delete":
                event["status"] = "deleted"
                events.append(event)
                continue

            assert href is not None
            canonical_href = _canonical_reference(href)
            candidate_file = folder / href
            sequence_file = candidate_file.resolve()
            try:
                sequence_file.relative_to(folder.resolve())
                # Reject symlinks in any component between the sequence root
                # and the referenced file, not just a symlink at the final path.
                relative_parts = Path(href).parts
                current_path = folder
                has_symlink_component = False
                for part in relative_parts:
                    current_path = current_path / part
                    if current_path.is_symlink():
                        has_symlink_component = True
                        break
                safe_file = (
                    not has_symlink_component
                    and sequence_file.is_file()
                    and sequence_file.resolve().is_relative_to(folder.resolve())
                )
            except ValueError:
                safe_file = False
            if not safe_file:
                issues.append({
                    "code": "DOCUMENT_FILE_MISSING", "severity": "WARNING",
                    "sequence": sequence, "leaf_id": leaf_id, "href": href,
                    "message": "Leaf href does not resolve to a regular file inside its sequence folder.",
                })

            prior_document = resolved_document if operation in {"replace", "append"} else None
            document_id = (
                prior_document["document_id"] if prior_document
                else f"{sequence}:{ordinal}:{href}"
            )
            active[active_key] = {
                "document_id": document_id, "href": href,
                "package_path": active_key,
                "canonical_path": canonical_href, "title": leaf.get("title"),
                "introduced_in_sequence": sequence,
                "last_operation": operation, "last_updated_in_sequence": sequence,
                "source_leaf_id": leaf_id, "file_present": safe_file,
                "history": ([*prior_document["history"]] if prior_document else [])
                           + [{"sequence": sequence, "operation": operation,
                               "href": href, "modified_file": raw_target,
                               "leaf_id": leaf_id}],
            }
            event["document_id"] = document_id
            event["status"] = "added" if operation == "new" else (
                "appended" if operation == "append" else "replaced"
            )
            events.append(event)

        summary["operations"] = dict(sorted(counts.items()))
        sequence_summaries.append(summary)

    documents = sorted(active.values(), key=lambda item: (item["canonical_path"], item["href"]))
    return {
        "ectd_version": ectd_version,
        "submission_root": str(root),
        "sequences_processed": len(sequence_summaries),
        "sequences": sequence_summaries,
        "operation_counts": dict(sorted(operation_counts.items())),
        "events": events,
        "active_documents": documents,
        "issues": issues,
        "summary": {
            "active_documents": len(documents),
            "lifecycle_events": len(events),
            "issues": len(issues),
            "unresolved_modified_file_references": sum(
                issue["code"] in {"MODIFIED_FILE_UNRESOLVED", "MODIFIED_FILE_AMBIGUOUS"}
                for issue in issues
            ),
        },
        "limitations": [
            "This adapter is limited to eCTD v3.2.2 lifecycle metadata.",
            "Modified-file resolution is exact/canonical-path based; ambiguous or unresolved references are never guessed.",
            "The engine does not infer regulatory acceptability, document equivalence, or approval status.",
            "Sequence indexes and referenced files are read only; source submission content is not modified.",
        ],
    }


def write_sequence_history_report(result: dict[str, Any], output_path: str | Path) -> Path:
    """Write a deterministic UTF-8 JSON lifecycle report."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\\n",
        encoding="utf-8",
    )
    return destination
