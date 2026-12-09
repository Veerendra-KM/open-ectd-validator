"""Initial validation engine.

Only checks explicitly implemented here are reported. This module does not
claim complete eCTD technical or regulatory validation.
"""

from pathlib import Path

from lxml import etree

from .models import Finding
from .scanner import scan_submission


def validate_xml_file(path: str | Path, submission_root: str | Path) -> list[Finding]:
    """Check whether one XML file is well-formed."""
    xml_path = Path(path)
    root = Path(submission_root).resolve()

    try:
        relative_path = str(xml_path.resolve().relative_to(root))
    except ValueError:
        relative_path = str(xml_path)

    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        recover=False,
        huge_tree=False,
    )

    try:
        etree.parse(str(xml_path), parser)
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


def validate_submission(root: str | Path) -> list[Finding]:
    """Run the currently implemented checks on an entire submission folder."""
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

    for xml_file in inventory.xml_files:
        findings.extend(validate_xml_file(xml_file, inventory.root))

    return findings
