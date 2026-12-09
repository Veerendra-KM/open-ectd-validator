"""Initial validation engine for local eCTD package checks.

This module deliberately reports only checks that are implemented. Passing
these checks is not confirmation of regulatory or full eCTD compliance.
"""

from pathlib import Path
from urllib.parse import unquote, urlsplit

from lxml import etree

from .models import Finding
from .scanner import scan_submission


def _relative_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _safe_xml_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        recover=False,
        huge_tree=False,
    )


def validate_xml_file(path: str | Path, submission_root: str | Path) -> list[Finding]:
    """Check whether one XML file is well-formed."""
    xml_path = Path(path)
    root = Path(submission_root).resolve()
    relative_path = _relative_path(xml_path, root)

    try:
        etree.parse(str(xml_path), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError) as exc:
        return [
            Finding(
                rule_id="XML-WF-001",
                severity="ERROR",
                message=f"XML is not well-formed or could not be read: {exc}",
                path=relative_path,
                recommendation="Check the XML syntax, encoding, and file accessibility.",
            )
        ]
    return []


def validate_xml_against_xsd(
    xml_path: str | Path,
    xsd_path: str | Path,
    submission_root: str | Path,
) -> list[Finding]:
    """Validate one XML file against a locally selected XSD.

    Network resolution is disabled. Local XSD imports/includes can be resolved
    by libxml2 relative to the schema file.
    """
    xml_file = Path(xml_path)
    schema_file = Path(xsd_path)
    root = Path(submission_root).resolve()
    relative_path = _relative_path(xml_file, root)

    try:
        schema_doc = etree.parse(str(schema_file), _safe_xml_parser())
        schema = etree.XMLSchema(schema_doc)
    except (etree.XMLSyntaxError, etree.XMLSchemaParseError, OSError) as exc:
        return [
            Finding(
                rule_id="XSD-001",
                severity="ERROR",
                message=f"The selected XSD could not be loaded: {exc}",
                path=str(schema_file),
                recommendation="Check that the schema is valid and that its local imports/includes are available.",
            )
        ]

    try:
        document = etree.parse(str(xml_file), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError) as exc:
        return [
            Finding(
                rule_id="XML-WF-001",
                severity="ERROR",
                message=f"XML is not well-formed or could not be read: {exc}",
                path=relative_path,
                recommendation="Correct the XML syntax before running schema validation.",
            )
        ]

    if schema.validate(document):
        return []

    return [
        Finding(
            rule_id="XSD-002",
            severity="ERROR",
            message=entry.message,
            path=relative_path,
            recommendation="Compare the XML element, attribute, and value with the selected XSD.",
        )
        for entry in schema.error_log
    ]


def _check_leaf_references(index_file: Path, submission_root: Path) -> list[Finding]:
    """Check local xlink:href references in an eCTD index.xml.

    References are resolved from the sequence folder containing index.xml.
    Relative references to earlier sequences are permitted when they remain
    inside the overall submission root. Remote URI references are not checked.
    """
    findings: list[Finding] = []
    sequence_root = index_file.parent.resolve()
    xlink_href = "{http://www.w3.org/1999/xlink}href"

    try:
        document = etree.parse(str(index_file), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError):
        # The XML well-formedness check reports the primary parsing failure.
        return findings

    for leaf in document.xpath("//*[local-name()='leaf']"):
        href = leaf.get(xlink_href) or leaf.get("href")
        if not href:
            continue

        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc:
            continue

        raw_path = unquote(parsed.path).replace("\\", "/")
        if not raw_path:
            continue

        target = (sequence_root / Path(raw_path)).resolve()
        try:
            target.relative_to(submission_root.resolve())
        except ValueError:
            findings.append(
                Finding(
                    rule_id="REF-002",
                    severity="ERROR",
                    message=f"Leaf reference resolves outside the submission package: {href}",
                    path=_relative_path(index_file, submission_root),
                    recommendation="Review the href and keep referenced content within the submission package.",
                )
            )
            continue

        if not target.is_file():
            findings.append(
                Finding(
                    rule_id="REF-001",
                    severity="ERROR",
                    message=f"Referenced leaf file does not exist: {href}",
                    path=_relative_path(index_file, submission_root),
                    recommendation="Restore the referenced file or correct the leaf href.",
                )
            )

    return findings


def validate_submission(
    root: str | Path,
    xsd_path: str | Path | None = None,
) -> list[Finding]:
    """Run implemented checks on a submission folder.

    If xsd_path is supplied, every XML file is checked against that same XSD.
    This is a generic user-selected schema check, not a regional eCTD profile.
    """
    inventory = scan_submission(root)
    findings: list[Finding] = []

    if not inventory.files:
        findings.append(
            Finding(
                rule_id="PKG-001",
                severity="WARNING",
                message="The selected folder contains no files.",
                path=".",
                recommendation="Select the submission package root and verify its contents.",
            )
        )
        return findings

    for xml_file in inventory.xml_files:
        findings.extend(validate_xml_file(xml_file, inventory.root))
        if xsd_path is not None:
            findings.extend(
                validate_xml_against_xsd(xml_file, xsd_path, inventory.root)
            )

    for index_file in inventory.files:
        if index_file.name.lower() == "index.xml":
            findings.extend(_check_leaf_references(index_file, inventory.root))

    return findings
