"""Conservative ICH eCTD v3.2.2 structural and lifecycle pre-checks.

These checks complement, but do not replace, validation against the official
ICH DTD/schema package and authority-specific validation criteria.
"""
from __future__ import annotations

from pathlib import Path

from lxml import etree

from .models import Finding
from .sequence_history import build_sequence_history

_XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
_ALLOWED_OPERATIONS = {"new", "replace", "append", "delete"}


def _finding(rule_id, severity, message, path, recommendation, *, line=None,
             source="Open eCTD Validator independent v3.2.2 pre-check",
             detail=None):
    return Finding(
        rule_id=rule_id, severity=severity, message=message, path=path,
        recommendation=recommendation, line=line,
        category="eCTD v3.2.2 structural/lifecycle",
        source=source, technical_detail=detail,
    )


def validate_v3_index_structure(submission_root: str | Path) -> list[Finding]:
    """Inspect each sequence index for core root and leaf metadata shape.

    The check deliberately does not claim DTD conformance. Missing operation
    is treated as New for lifecycle reconstruction, consistent with the
    project's separately documented v3.2.2 history convention.
    """
    root = Path(submission_root).expanduser().resolve()
    findings: list[Finding] = []
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    for sequence in sorted(root.iterdir(), key=lambda item: item.name):
        if (not sequence.is_dir() or sequence.is_symlink()
                or len(sequence.name) != 4 or not sequence.name.isdigit()):
            continue
        index = sequence / "index.xml"
        if not index.is_file() or index.is_symlink():
            continue
        relative = f"{sequence.name}/index.xml"
        try:
            document = etree.parse(
                str(index),
                etree.XMLParser(resolve_entities=False, no_network=True,
                                load_dtd=False, recover=False, huge_tree=False),
            )
        except (OSError, etree.XMLSyntaxError):
            # The generic XML parser already reports malformed indexes.
            continue

        document_root = document.getroot()
        if etree.QName(document_root).localname.lower() != "ectd":
            findings.append(_finding(
                "V3-INDEX-001", "ERROR",
                "The sequence index document root is not an eCTD <ectd> element.",
                relative, "Confirm the selected package is an eCTD v3.2.2 sequence and use its correct index.xml.",
                line=document_root.sourceline,
            ))

        seen_ids: set[str] = set()
        for leaf in document.xpath("//*[local-name()='leaf']"):
            leaf_id = leaf.get("ID") or leaf.get("id")
            if not leaf_id:
                findings.append(_finding(
                    "V3-LEAF-001", "ERROR",
                    "Leaf element is missing its identifier.",
                    relative, "Provide a unique leaf ID as required by the applicable eCTD v3.2.2 structure.",
                    line=leaf.sourceline,
                ))
            elif leaf_id in seen_ids:
                # Existing LIFE-001 also reports duplicate IDs. Keep this
                # module focused on missing IDs and lifecycle semantics.
                pass
            else:
                seen_ids.add(leaf_id)

            href = leaf.get(_XLINK_HREF)
            if not href:
                findings.append(_finding(
                    "V3-LEAF-002", "ERROR",
                    "Leaf element is missing the xlink:href file reference.",
                    relative, "Add the correct package-relative xlink:href for this leaf.",
                    line=leaf.sourceline,
                ))

            if not (leaf.get("title") or "").strip():
                findings.append(_finding(
                    "V3-LEAF-003", "ERROR",
                    "Leaf element is missing its title.",
                    relative, "Provide a meaningful leaf title consistent with the applicable eCTD specification.",
                    line=leaf.sourceline,
                ))

            operation = (leaf.get("operation") or "New").strip().lower()
            if operation not in _ALLOWED_OPERATIONS:
                findings.append(_finding(
                    "V3-LIFE-001", "ERROR",
                    f"Leaf contains an unsupported lifecycle operation: {operation!r}.",
                    relative, "Use a supported v3.2.2 lifecycle operation and confirm its context against the official specification.",
                    line=leaf.sourceline,
                ))
                continue

            modified_file = (leaf.get("modified-file") or "").strip()
            if operation == "new" and modified_file:
                findings.append(_finding(
                    "V3-LIFE-002", "ERROR",
                    "New leaf contains a modified-file reference.",
                    relative, "Review whether the operation should be New or whether the modified-file attribute is extraneous.",
                    line=leaf.sourceline,
                ))
            elif operation in {"replace", "append", "delete"} and not modified_file:
                findings.append(_finding(
                    "V3-LIFE-003", "ERROR",
                    f"{operation.title()} leaf is missing its modified-file reference.",
                    relative, "Identify the prior document targeted by this lifecycle operation and provide the correct modified-file reference.",
                    line=leaf.sourceline,
                ))

    return findings


def validate_v3_lifecycle_history(submission_root: str | Path) -> list[Finding]:
    """Translate sequence-history reconstruction issues into actionable findings."""
    result = build_sequence_history(submission_root, ectd_version="3.2.2")
    findings: list[Finding] = []
    issue_map = {
        "MODIFIED_FILE_UNRESOLVED": ("V3-LIFE-004", "WARNING"),
        "MODIFIED_FILE_AMBIGUOUS": ("V3-LIFE-005", "ERROR"),
        "UNSUPPORTED_LIFECYCLE_OPERATION": ("V3-LIFE-001", "ERROR"),
        "INVALID_OR_MISSING_HREF": ("V3-LEAF-002", "ERROR"),
        "MODIFIED_FILE_MISSING_OR_UNSAFE": ("V3-LIFE-003", "ERROR"),
        "DOCUMENT_FILE_MISSING": ("V3-LEAF-004", "ERROR"),
        "DUPLICATE_ACTIVE_DOCUMENT_REFERENCE": ("V3-LIFE-006", "WARNING"),
        "SEQUENCE_INDEX_MISSING": ("V3-INDEX-002", "ERROR"),
        "SEQUENCE_INDEX_UNREADABLE": ("V3-INDEX-003", "ERROR"),
    }
    for issue in result.get("issues", []):
        mapped = issue_map.get(issue.get("code"))
        if not mapped:
            continue
        rule_id, severity = mapped
        sequence = issue.get("sequence", "")
        path = issue.get("path") or (f"{sequence}/index.xml" if sequence else ".")
        findings.append(_finding(
            rule_id, severity, issue.get("message", "Lifecycle history issue."),
            path,
            "Review the sequence indexes and document lineage. Resolve the reference explicitly; the validator does not guess ambiguous document identities.",
            detail=str({key: value for key, value in issue.items()
                        if key not in {"message", "path"}}),
        ))
    return findings


def validate_v3_package(submission_root: str | Path) -> list[Finding]:
    """Run implemented generic structural and lifecycle pre-checks for v3.2.2."""
    return (
        validate_v3_index_structure(submission_root)
        + validate_v3_lifecycle_history(submission_root)
    )
