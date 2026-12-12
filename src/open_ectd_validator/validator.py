"""Validation engine for local eCTD package inspection.

Only explicitly implemented checks are reported. Passing these checks is not
confirmation of regulatory or full eCTD compliance.
"""

import hashlib
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lxml import etree

from .models import Finding
from .profiles import load_profile
from .rule_engine import execute_profile
from .scanner import scan_submission
from .v3_validation import validate_v3_package

SEQUENCE_NAME = re.compile(r"^\d{4}$")
MD5_TOKEN = re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")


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
                line=getattr(exc, "position", (None, None))[0],
                column=getattr(exc, "position", (None, None))[1],
                category="XML syntax",
                source="lxml XML parser",
                technical_detail=str(exc),
            )
        ]
    return []


def validate_xml_against_xsd(
    xml_path: str | Path,
    xsd_path: str | Path,
    submission_root: str | Path,
) -> list[Finding]:
    """Validate one explicitly selected XML document against a local XSD."""
    xml_file = Path(xml_path)
    schema_file = Path(xsd_path)
    root = Path(submission_root).resolve()
    relative_path = _relative_path(xml_file, root)

    try:
        xml_file.resolve().relative_to(root)
    except ValueError:
        return [
            Finding(
                rule_id="XSD-003",
                severity="ERROR",
                message="The XML selected for schema validation is outside the submission folder.",
                path=str(xml_file),
                recommendation="Select an XML document inside the chosen submission package.",
            )
        ]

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
            line=entry.line or None,
            column=entry.column or None,
            category="XSD validation",
            source="Selected local XSD",
            technical_detail=f"domain={entry.domain_name}; type={entry.type_name}; level={entry.level_name}",
        )
        for entry in schema.error_log
    ]


def _check_leaf_references(index_file: Path, submission_root: Path) -> list[Finding]:
    """Check sequence-local leaf references and declared file checksums."""
    findings: list[Finding] = []
    sequence_root = index_file.parent.resolve()
    xlink_href = "{http://www.w3.org/1999/xlink}href"

    try:
        document = etree.parse(str(index_file), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError):
        return findings

    for leaf in document.xpath("//*[local-name()='leaf']"):
        href = leaf.get(xlink_href) or leaf.get("href")
        if not href:
            continue

        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc or href.startswith("//"):
            findings.append(Finding(
                rule_id="REF-003", severity="ERROR",
                message=f"Leaf reference is not a package-relative path: {href}",
                path=_relative_path(index_file, submission_root),
                recommendation="Use a package-relative href for the document in this sequence.",
                category="eCTD leaf reference",
            ))
            continue

        raw_path = unquote(parsed.path).replace("\\", "/")
        if not raw_path:
            continue

        candidate = sequence_root / Path(raw_path)
        target = candidate.resolve()
        try:
            target.relative_to(sequence_root)
            # Symlinks are not accepted as package references, even when
            # their destination happens to remain inside the sequence.
            current = sequence_root
            symlink_component = False
            for part in Path(raw_path).parts:
                current = current / part
                if current.is_symlink():
                    symlink_component = True
                    break
            if symlink_component:
                raise ValueError("Leaf reference traverses a symbolic link.")
        except ValueError:
            findings.append(Finding(
                rule_id="REF-002", severity="ERROR",
                message=f"Leaf reference escapes its sequence folder or traverses a symbolic link: {href}",
                path=_relative_path(index_file, submission_root),
                recommendation="Keep the referenced file within the current sequence folder and avoid symbolic links.",
                category="eCTD leaf reference",
            ))
            continue

        if not target.is_file():
            findings.append(Finding(
                rule_id="REF-001", severity="ERROR",
                message=f"Referenced leaf file does not exist: {href}",
                path=_relative_path(index_file, submission_root),
                recommendation="Restore the referenced file or correct the leaf href.",
                category="eCTD leaf reference",
            ))
            continue

        checksum = (leaf.get("checksum") or "").strip()
        checksum_type = (leaf.get("checksum-type") or "").strip().upper()
        if not checksum or not checksum_type:
            findings.append(Finding(
                rule_id="CHK-001", severity="WARNING",
                message=f"Leaf does not contain both checksum and checksum-type attributes: {href}",
                path=_relative_path(index_file, submission_root),
                recommendation="Confirm the applicable eCTD version and regional specification, then include the required file-integrity metadata.",
                category="eCTD file integrity",
            ))
            continue
        if checksum_type != "MD5":
            findings.append(Finding(
                rule_id="CHK-002", severity="WARNING",
                message=f"Checksum algorithm {checksum_type!r} is not supported by this v3.2.2 checksum verifier.",
                path=_relative_path(index_file, submission_root),
                recommendation="Verify the checksum algorithm against the governing specification. This verifier currently computes MD5 only.",
                category="eCTD file integrity",
                technical_detail=f"href={href}; checksum_type={checksum_type}",
            ))
            continue
        if not re.fullmatch(r"[0-9a-fA-F]{32}", checksum):
            findings.append(Finding(
                rule_id="CHK-003", severity="ERROR",
                message=f"Leaf contains a malformed MD5 checksum: {href}",
                path=_relative_path(index_file, submission_root),
                recommendation="Provide a 32-character hexadecimal MD5 digest for the referenced file.",
                category="eCTD file integrity",
            ))
            continue
        actual = hashlib.md5(target.read_bytes()).hexdigest()
        if actual != checksum.lower():
            findings.append(Finding(
                rule_id="CHK-004", severity="ERROR",
                message=f"Leaf file checksum does not match the referenced file: {href}",
                path=_relative_path(index_file, submission_root),
                recommendation="Restore the intended document or regenerate its checksum using the applicable publishing workflow.",
                category="eCTD file integrity",
                source="ICH eCTD v3.2.2 leaf checksum",
                technical_detail=f"expected_md5={checksum.lower()}; actual_md5={actual}",
            ))

    return findings


def _check_duplicate_leaf_ids(index_file: Path, submission_root: Path) -> list[Finding]:
    """Report duplicate non-empty leaf IDs within one sequence index."""
    try:
        document = etree.parse(str(index_file), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError):
        return []

    seen: set[str] = set()
    duplicates: set[str] = set()
    for leaf in document.xpath("//*[local-name()='leaf']"):
        leaf_id = leaf.get("ID") or leaf.get("id")
        if not leaf_id:
            continue
        if leaf_id in seen:
            duplicates.add(leaf_id)
        seen.add(leaf_id)

    return [
        Finding(
            rule_id="LIFE-001",
            severity="ERROR",
            message=f"Duplicate leaf identifier found in this sequence: {leaf_id}",
            path=_relative_path(index_file, submission_root),
            recommendation="Ensure each leaf ID is unique within the sequence index.",
        )
        for leaf_id in sorted(duplicates)
    ]


def _check_sequence_checksum(sequence_dir: Path, submission_root: Path) -> list[Finding]:
    """Verify index-md5.txt against index.xml when a checksum file is present.

    The file must contain exactly one unambiguous 32-character hexadecimal
    MD5 token. Other formats are reported for manual review rather than guessed.
    """
    index_file = sequence_dir / "index.xml"
    checksum_file = sequence_dir / "index-md5.txt"
    rel_checksum = _relative_path(checksum_file, submission_root)

    if not checksum_file.is_file():
        return [
            Finding(
                rule_id="MD5-000",
                severity="WARNING",
                message="No index-md5.txt was found; the sequence index checksum could not be verified.",
                path=_relative_path(sequence_dir, submission_root),
                recommendation="If the applicable submission specification requires this file, include it and verify the expected format.",
            )
        ]

    if not index_file.is_file():
        return [
            Finding(
                rule_id="MD5-001",
                severity="ERROR",
                message="index-md5.txt exists but index.xml is missing.",
                path=rel_checksum,
                recommendation="Restore the matching index.xml or review the sequence package.",
            )
        ]

    try:
        checksum_text = checksum_file.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        return [
            Finding(
                rule_id="MD5-002",
                severity="ERROR",
                message=f"Checksum file could not be read as ASCII: {exc}",
                path=rel_checksum,
                recommendation="Check the checksum file encoding and contents.",
            )
        ]

    tokens = MD5_TOKEN.findall(checksum_text)
    if len(tokens) != 1:
        return [
            Finding(
                rule_id="MD5-002",
                severity="WARNING",
                message="Checksum file does not contain exactly one recognizable MD5 value; it was not interpreted.",
                path=rel_checksum,
                recommendation="Review the checksum file format against the applicable technical specification.",
            )
        ]

    actual = hashlib.md5(index_file.read_bytes()).hexdigest()
    expected = tokens[0].lower()
    if actual != expected:
        return [
            Finding(
                rule_id="MD5-003",
                severity="ERROR",
                message="The index.xml MD5 checksum does not match index-md5.txt.",
                path=rel_checksum,
                recommendation="Regenerate the checksum using the required submission workflow and recheck index.xml integrity.",
            )
        ]

    return []



def _check_unreferenced_module_files(
    sequence_dir: Path,
    submission_root: Path,
) -> list[Finding]:
    """Report unreferenced files in CTD module folders as informational candidates."""
    import os

    index_file = sequence_dir / "index.xml"
    try:
        document = etree.parse(str(index_file), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError):
        return []
    referenced: set[Path] = set()
    for leaf in document.xpath("//*[local-name()='leaf']"):
        href = leaf.get("{http://www.w3.org/1999/xlink}href") or leaf.get("href")
        if not href:
            continue
        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc:
            continue
        target = (sequence_dir / unquote(parsed.path)).resolve()
        try:
            target.relative_to(sequence_dir.resolve())
        except ValueError:
            continue
        referenced.add(target)

    findings: list[Finding] = []
    module_roots = [
        child for child in sequence_dir.iterdir()
        if child.is_dir() and not child.is_symlink()
        and child.name.casefold() in {"m1", "m2", "m3", "m4", "m5"}
    ]
    for module_root in module_roots:
        for current, directories, filenames in os.walk(module_root, followlinks=False):
            current_path = Path(current)
            directories[:] = [
                name for name in directories
                if not (current_path / name).is_symlink()
            ]
            for filename in filenames:
                candidate = current_path / filename
                if candidate.is_symlink() or filename.startswith("."):
                    continue
                resolved = candidate.resolve()
                if resolved in referenced or not candidate.is_file():
                    continue
                findings.append(Finding(
                    rule_id="SEQ-004", severity="INFO",
                    message="A file in a CTD module folder is not referenced by a leaf in this sequence index.",
                    path=_relative_path(candidate, submission_root),
                    recommendation="Confirm whether this is an intentionally unreferenced support file or whether a leaf reference is missing. This is an informational orphan candidate, not an automatic validation failure.",
                    category="Sequence package integrity",
                    source="Open eCTD Validator independent package inventory",
                    technical_detail=f"sequence={sequence_dir.name}; module={module_root.name}",
                ))
    return findings


def _check_sequence_structure(root: Path, directories: tuple[Path, ...]) -> list[Finding]:
    """Inspect immediate child folders that use four-digit sequence names."""
    findings: list[Finding] = []
    # Enumerate the selected root directly. This is intentionally independent
    # of the recursive inventory so empty sequence folders are not missed by
    # scanners or filesystems that optimize empty-directory traversal.
    try:
        candidates = tuple(root.iterdir())
    except OSError as exc:
        return [
            Finding(
                rule_id="SEQ-003",
                severity="WARNING",
                message=f"Could not inspect the submission root for sequence folders: {exc}",
                path=".",
                recommendation="Check folder permissions and retry the inspection.",
            )
        ]

    sequence_dirs = sorted(
        (
            path for path in candidates
            if path.is_dir() and not path.is_symlink()
            and SEQUENCE_NAME.fullmatch(path.name)
        ),
        key=lambda path: int(path.name),
    )

    if not sequence_dirs:
        return [
            Finding(
                rule_id="SEQ-000",
                severity="INFO",
                message="No four-digit sequence folders were detected directly under the selected root.",
                path=".",
                recommendation="Confirm that the selected folder is the sequence-package root and that its structure matches the intended eCTD version.",
            )
        ]

    numbers = [int(path.name) for path in sequence_dirs]
    for sequence_dir in sequence_dirs:
        index_file = sequence_dir / "index.xml"
        if not index_file.is_file():
            findings.append(
                Finding(
                    rule_id="SEQ-001",
                    severity="ERROR",
                    message=f"Sequence folder {sequence_dir.name} does not contain index.xml.",
                    path=_relative_path(sequence_dir, root),
                    recommendation="Check the sequence folder and restore its index.xml if required.",
                )
            )
        findings.extend(_check_sequence_checksum(sequence_dir, root))
        if index_file.is_file():
            findings.extend(_check_duplicate_leaf_ids(index_file, root))
            findings.extend(_check_unreferenced_module_files(sequence_dir, root))

    for previous, current in zip(numbers, numbers[1:]):
        if current - previous > 1:
            findings.append(
                Finding(
                    rule_id="SEQ-002",
                    severity="INFO",
                    message=f"Sequence numbering has a gap between {previous:04d} and {current:04d}.",
                    path=".",
                    recommendation="Confirm whether omitted sequence numbers are expected for this submission package.",
                )
            )

    return findings


def _check_local_dtd_dependencies(dtd_file: Path, package_root: Path,
                                  visited: set[Path] | None = None) -> None:
    """Reject network or out-of-package external DTD modules before libxml loads them."""
    visited = visited or set()
    resolved = dtd_file.resolve()
    if resolved in visited:
        return
    visited.add(resolved)
    try:
        source = resolved.read_text(encoding="latin-1")
        source = re.sub(r"<!--.*?-->", "", source, flags=re.DOTALL)
    except OSError as exc:
        raise etree.DTDParseError(f"Could not read local DTD dependency {resolved}: {exc}") from exc

    pattern = re.compile(
        r"""\bSYSTEM\s+["']([^"']+)["']|\bPUBLIC\s+["'][^"']*["']\s+["']([^"']+)["']""",
        re.IGNORECASE,
    )
    for match in pattern.finditer(source):
        system_id = match.group(1) or match.group(2)
        parsed = urlsplit(system_id)
        if parsed.scheme or parsed.netloc or system_id.startswith("//"):
            raise etree.DTDParseError(
                f"Network DTD dependency is not permitted: {system_id}"
            )
        dependency = (resolved.parent / unquote(parsed.path)).resolve()
        try:
            dependency.relative_to(package_root.resolve())
        except ValueError as exc:
            raise etree.DTDParseError(
                f"DTD dependency escapes the selected local package: {system_id}"
            ) from exc
        if not dependency.is_file():
            raise etree.DTDParseError(
                f"Required local DTD dependency is missing: {system_id}"
            )
        _check_local_dtd_dependencies(dependency, package_root, visited)


def _load_local_dtd(dtd_path: str | Path) -> etree.DTD:
    """Load a DTD with network access disabled and relative local modules enabled."""
    schema_file = Path(dtd_path).expanduser().resolve()
    _check_local_dtd_dependencies(schema_file, schema_file.parent)
    doctype_url = schema_file.as_uri().replace("&", "&amp;").replace('"', "%22")
    wrapper = f'<!DOCTYPE __dtd_probe__ SYSTEM "{doctype_url}"><__dtd_probe__/>'.encode("utf-8")
    parser = etree.XMLParser(
        load_dtd=True, resolve_entities=False, no_network=True,
        recover=False, huge_tree=False,
    )
    document = etree.fromstring(wrapper, parser)
    network_errors = [
        entry.message for entry in parser.error_log
        if "network" in entry.message.lower()
    ]
    if network_errors:
        raise etree.DTDParseError("; ".join(network_errors))
    dtd = document.getroottree().docinfo.externalDTD
    if dtd is None:
        raise etree.DTDParseError("The selected local DTD did not load.")
    return dtd


def validate_xml_against_dtd(
    xml_path: str | Path,
    dtd_path: str | Path,
    submission_root: str | Path,
) -> list[Finding]:
    """Validate one local XML document against a user-selected local DTD.

    DTD modules must remain beside the selected DTD at their relative paths.
    Network access and entity expansion are disabled for the XML instance.
    """
    xml_file = Path(xml_path)
    schema_file = Path(dtd_path)
    root = Path(submission_root).resolve()
    relative_path = _relative_path(xml_file, root)

    try:
        xml_file.resolve().relative_to(root)
    except ValueError:
        return [Finding(
            rule_id="DTD-003", severity="ERROR",
            message="The XML selected for DTD validation is outside the submission folder.",
            path=str(xml_file),
            recommendation="Select an XML document inside the chosen submission package.",
        )]

    if not schema_file.is_file():
        return [Finding(
            rule_id="DTD-001", severity="ERROR",
            message="The selected DTD file does not exist.",
            path=str(schema_file),
            recommendation="Select the official local DTD for the intended XML document and retain its companion modules.",
        )]

    try:
        dtd = _load_local_dtd(schema_file)
    except (etree.DTDParseError, etree.XMLSyntaxError, OSError) as exc:
        return [Finding(
            rule_id="DTD-001", severity="ERROR",
            message=f"The selected DTD could not be loaded: {exc}",
            path=str(schema_file),
            recommendation="Check the DTD syntax and ensure all required companion modules are present at their expected relative paths.",
        )]

    try:
        document = etree.parse(str(xml_file), _safe_xml_parser())
    except (etree.XMLSyntaxError, OSError) as exc:
        return [Finding(
            rule_id="XML-WF-001", severity="ERROR",
            message=f"XML is not well-formed or could not be read: {exc}",
            path=relative_path,
            recommendation="Correct the XML syntax before DTD validation.",
        )]

    if dtd.validate(document):
        return []

    return [
        Finding(
            rule_id="DTD-002", severity="ERROR",
            message=entry.message,
            path=relative_path,
            recommendation="Compare the XML document with the selected DTD version and verify all companion DTD modules.",
            line=entry.line or None,
            column=entry.column or None,
            category="DTD validation",
            source="Selected local DTD",
            technical_detail=f"domain={entry.domain_name}; type={entry.type_name}; level={entry.level_name}",
        )
        for entry in dtd.error_log
    ]


def validate_v3_index_dtd(
    submission_root: str | Path,
    dtd_path: str | Path,
) -> list[Finding]:
    """Validate every detected v3.2.2 sequence index.xml against a local ICH DTD.

    The DTD and any companion modules must be supplied locally. The official
    ICH DTD MD5 is reported as a separate provenance check; a mismatch does
    not prevent validation because repackaging or a different DTD revision
    may be intentional and must be assessed by the operator.
    """
    root = Path(submission_root).resolve()
    schema_file = Path(dtd_path).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    findings: list[Finding] = []
    try:
        sequences = sorted(
            (item for item in root.iterdir()
             if item.is_dir() and not item.is_symlink()
             and SEQUENCE_NAME.fullmatch(item.name)),
            key=lambda item: int(item.name),
        )
    except OSError as exc:
        return [Finding(
            rule_id="V3-DTD-001", severity="WARNING",
            message=f"Could not enumerate sequence folders for DTD validation: {exc}",
            path=".", recommendation="Check package folder permissions and retry.",
        )]

    if not schema_file.is_file():
        return [Finding(
            rule_id="V3-DTD-001", severity="ERROR",
            message="The selected ICH v3.2.2 DTD file does not exist.",
            path=str(schema_file),
            recommendation="Select the official ICH eCTD v3.2.2 DTD from a trusted local package.",
        )]

    digest = hashlib.md5(schema_file.read_bytes()).hexdigest()
    official_digest = "1d6f631cc6b6357f0f4fe378e5f79a27"
    if digest != official_digest:
        findings.append(Finding(
            rule_id="V3-DTD-003", severity="WARNING",
            message="The selected DTD MD5 does not match the published ICH eCTD DTD checksum.",
            path=str(schema_file),
            recommendation="Verify the DTD package, version and provenance against the official ICH download before relying on validation results.",
            category="DTD package provenance",
            source="ICH eCTD v3.2.2 Specification and Related Files",
            technical_detail=f"selected_md5={digest}; published_ich_md5={official_digest}",
        ))
    else:
        findings.append(Finding(
            rule_id="V3-DTD-004", severity="INFO",
            message="The selected DTD MD5 matches the published ICH eCTD DTD checksum.",
            path=str(schema_file),
            category="DTD package provenance",
            source="ICH eCTD v3.2.2 Specification and Related Files",
            technical_detail=f"md5={digest}",
        ))

    for sequence in sequences:
        index_file = sequence / "index.xml"
        if not index_file.is_file() or index_file.is_symlink():
            continue
        findings.extend(validate_xml_against_dtd(
            index_file, schema_file, root,
        ))
    return findings



def validate_stf_documents(
    submission_root: str | Path,
    stf_dtd_path: str | Path,
) -> list[Finding]:
    """Validate conventionally named ICH STF XML documents with local STF DTD 2.2.

    Only files named stf-*.xml beneath detected four-digit sequence folders
    are considered. The ICH STF DTD is distinct from the eCTD backbone DTD.
    """
    import os

    root = Path(submission_root).expanduser().resolve()
    schema_file = Path(stf_dtd_path).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    if not schema_file.is_file():
        return [Finding(
            rule_id="STF-DTD-001", severity="ERROR",
            message="The selected ICH STF DTD file does not exist.",
            path=str(schema_file),
            recommendation="Select the official local ICH STF DTD v2.2 package and retain its companion modules.",
            category="STF DTD validation",
            source="ICH Study Tagging File Specification",
        )]

    findings: list[Finding] = []
    official_digest = "0972c10a4dadf3df5d2f41b2026a4a5c"
    try:
        digest = hashlib.md5(schema_file.read_bytes()).hexdigest()
    except OSError as exc:
        return [Finding(
            rule_id="STF-DTD-001", severity="ERROR",
            message=f"The selected STF DTD could not be read: {exc}",
            path=str(schema_file),
            recommendation="Check local file permissions and reselect the official STF DTD.",
            category="STF DTD package",
        )]
    if digest == official_digest:
        findings.append(Finding(
            rule_id="STF-DTD-003", severity="INFO",
            message="The selected STF DTD MD5 matches the published ICH STF DTD checksum.",
            path=str(schema_file),
            category="STF DTD package provenance",
            source="ICH Study Tagging File Specification and Related Files",
            technical_detail=f"md5={digest}; version=2.2",
        ))
    else:
        findings.append(Finding(
            rule_id="STF-DTD-004", severity="WARNING",
            message="The selected STF DTD MD5 does not match the published ICH STF DTD checksum.",
            path=str(schema_file),
            recommendation="Verify that the selected file is the official ICH STF DTD v2.2 and that its package has not been altered.",
            category="STF DTD package provenance",
            source="ICH Study Tagging File Specification and Related Files",
            technical_detail=f"selected_md5={digest}; published_ich_md5={official_digest}",
        ))

    try:
        _load_local_dtd(schema_file)
    except (etree.DTDParseError, etree.XMLSyntaxError, OSError) as exc:
        findings.append(Finding(
            rule_id="STF-DTD-001", severity="ERROR",
            message=f"The selected local STF DTD could not be loaded: {exc}",
            path=str(schema_file),
            recommendation="Check the DTD syntax and retain all companion modules at their relative paths.",
            category="STF DTD package",
            source="Selected local STF DTD",
            technical_detail=str(exc),
        ))
        return findings

    sequences = sorted(
        (item for item in root.iterdir()
         if item.is_dir() and not item.is_symlink()
         and SEQUENCE_NAME.fullmatch(item.name)),
        key=lambda item: int(item.name),
    )
    stf_files: list[Path] = []
    for sequence in sequences:
        for current, directories, filenames in os.walk(sequence, followlinks=False):
            current_path = Path(current)
            directories[:] = [
                name for name in directories
                if not (current_path / name).is_symlink()
            ]
            for filename in filenames:
                candidate = current_path / filename
                if (filename.lower().startswith("stf-")
                        and filename.lower().endswith(".xml")
                        and not candidate.is_symlink()):
                    try:
                        candidate.resolve().relative_to(root)
                    except ValueError:
                        findings.append(Finding(
                            rule_id="STF-DTD-002", severity="ERROR",
                            message="STF XML path resolves outside the selected submission package.",
                            path=str(candidate),
                            recommendation="Keep STF files inside the relevant sequence package and remove unsafe path links.",
                            category="STF package reference",
                        ))
                        continue
                    stf_files.append(candidate)

    if not stf_files:
        findings.append(Finding(
            rule_id="STF-DTD-005", severity="INFO",
            message="No conventionally named stf-*.xml files were detected; STF DTD validation was not performed.",
            path=".",
            recommendation="If this submission contains study-tagging files, confirm their names and locations against the ICH STF specification and regional guidance.",
            category="STF DTD validation coverage",
            source="ICH Study Tagging File Specification v2.6.1",
        ))
        return findings

    for stf_file in sorted(stf_files):
        findings.extend(validate_xml_against_dtd(stf_file, schema_file, root))
        relative = _relative_path(stf_file, root)
        try:
            document = etree.parse(str(stf_file), _safe_xml_parser())
        except (etree.XMLSyntaxError, OSError):
            continue
        dtd_version = (document.getroot().get("dtd-version") or "").strip()
        if dtd_version != "2.2":
            findings.append(Finding(
                rule_id="STF-DTD-006", severity="WARNING",
                message=f"STF document declares DTD version {dtd_version or '(missing)'}, while this execution pack supports STF DTD 2.2.",
                path=relative,
                recommendation="Confirm the STF DTD version and select a matching, supported local DTD package.",
                category="STF version metadata",
                source="ICH STF DTD v2.6.1",
            ))

        sequence_root = next(
            (sequence for sequence in sequences if stf_file.is_relative_to(sequence)),
            None,
        )
        index_file = sequence_root / "index.xml" if sequence_root else None
        if index_file is None or not index_file.is_file():
            continue
        try:
            index_document = etree.parse(str(index_file), _safe_xml_parser())
        except (etree.XMLSyntaxError, OSError):
            continue
        for leaf in index_document.xpath("//*[local-name()='leaf']"):
            href = leaf.get("{http://www.w3.org/1999/xlink}href") or ""
            if not href:
                continue
            parsed_href = urlsplit(href)
            if parsed_href.scheme or parsed_href.netloc:
                continue
            target = (index_file.parent / unquote(parsed_href.path)).resolve()
            if target != stf_file.resolve():
                continue
            leaf_version = " ".join((leaf.get("version") or "").casefold().split())
            expected_version = f"stf version {dtd_version}".casefold()
            if leaf_version and leaf_version != expected_version:
                findings.append(Finding(
                    rule_id="STF-DTD-007", severity="WARNING",
                    message="The STF leaf version attribute does not match the STF XML dtd-version.",
                    path=_relative_path(index_file, root),
                    recommendation="Align the leaf version metadata with the STF DTD version declared in the referenced STF XML, using the exact version terminology required by FDA guidance.",
                    category="STF version metadata",
                    source="FDA eCTD Validation Criteria 4.7, criteria 1765 and 1782",
                    technical_detail=f"leaf_version={leaf.get('version')}; stf_dtd_version={dtd_version}",
                ))
            elif not leaf_version:
                findings.append(Finding(
                    rule_id="STF-DTD-008", severity="WARNING",
                    message="The leaf referencing this STF does not declare its STF version.",
                    path=_relative_path(index_file, root),
                    recommendation="Confirm the required STF version attribute against the applicable regional specification.",
                    category="STF version metadata",
                ))
    return findings


def validate_eu_module_1(
    submission_root: str | Path,
    dtd_path: str | Path | None = None,
) -> list[Finding]:
    """Run the implemented EU M1 regional-backbone pre-check.

    Checks that eu-regional.xml is present at the root of each detected
    four-digit sequence folder. If a local EU regional DTD is supplied,
    validates the XML against it. This does not implement the full EU
    Validation Criteria v8.2, metadata, CV, or all M1 placement rules.
    """
    root = Path(submission_root).resolve()
    try:
        sequence_dirs = sorted((
            path for path in root.iterdir()
            if path.is_dir() and not path.is_symlink()
            and SEQUENCE_NAME.fullmatch(path.name)
        ), key=lambda path: int(path.name))
    except OSError as exc:
        return [Finding(
            rule_id="EU-M1-001", severity="WARNING",
            message=f"EU Module 1 pre-check could not inspect the submission root: {exc}",
            path=".", recommendation="Check folder permissions and retry the pre-check.",
        )]

    findings: list[Finding] = []
    for sequence_dir in sequence_dirs:
        regional_xml = sequence_dir / "eu-regional.xml"
        if not regional_xml.is_file():
            findings.append(Finding(
                rule_id="EU-M1-001", severity="ERROR",
                message="EU Module 1 pre-check: sequence is missing eu-regional.xml at the sequence root.",
                path=_relative_path(regional_xml, root),
                recommendation="Confirm the applicable EU M1 specification and include the EU regional backbone in this sequence.",
            ))
        elif dtd_path is not None:
            findings.extend(validate_xml_against_dtd(regional_xml, dtd_path, root))

    if dtd_path is None and sequence_dirs:
        findings.append(Finding(
            rule_id="EU-M1-004", severity="INFO",
            message="EU regional DTD validation was skipped because no local DTD was selected; only eu-regional.xml presence was checked.",
            path=".",
            recommendation="Select the official EU M1 v3.1 DTD file. Keep eu-envelope.mod and eu-leaf.mod in their original relative locations.",
        ))
    return findings



def validate_fda_criterion_1306(submission_root: str | Path) -> list[Finding]:
    """Scoped FDA criterion 1306 pre-check for unreferenced M1-M5 content files.

    Only files beneath immediate m1-m5 directories are considered. Sequence
    backbones, utility resources, and files outside those module directories
    are intentionally out of scope. This is not a complete FDA file-inventory
    validator and must be interpreted as an independent pre-check.
    """
    root = Path(submission_root).resolve()
    try:
        sequence_dirs = sorted((
            path for path in root.iterdir()
            if path.is_dir() and not path.is_symlink()
            and SEQUENCE_NAME.fullmatch(path.name)
        ), key=lambda path: int(path.name))
    except OSError as exc:
        return [Finding(
            rule_id="FDA-CRIT-1306", severity="WARNING",
            message=f"FDA criterion 1306 pre-check could not inspect the submission root: {exc}",
            path=".",
            recommendation="Check folder permissions and retry the pre-check.",
            category="File checks", source="FDA eCTD Validation Criteria 4.7",
            technical_detail=str(exc),
        )]

    findings: list[Finding] = []
    xlink_href = "{http://www.w3.org/1999/xlink}href"
    module_names = {"m1", "m2", "m3", "m4", "m5"}
    for sequence_dir in sequence_dirs:
        index_file = sequence_dir / "index.xml"
        if not index_file.is_file():
            continue
        try:
            document = etree.parse(str(index_file), _safe_xml_parser())
        except (etree.XMLSyntaxError, OSError):
            continue

        referenced: set[Path] = set()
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
            target = (sequence_dir / Path(raw_path)).resolve()
            try:
                target.relative_to(sequence_dir.resolve())
            except ValueError:
                continue
            referenced.add(target)

        try:
            module_dirs = [
                path for path in sequence_dir.iterdir()
                if path.is_dir() and not path.is_symlink()
                and path.name.lower() in module_names
            ]
        except OSError:
            continue
        for module_dir in module_dirs:
            for candidate in module_dir.rglob("*"):
                if candidate.is_symlink() or not candidate.is_file():
                    continue
                resolved = candidate.resolve()
                try:
                    resolved.relative_to(sequence_dir.resolve())
                except ValueError:
                    continue
                if resolved in referenced:
                    continue
                findings.append(Finding(
                    rule_id="FDA-CRIT-1306", severity="ERROR",
                    message=(
                        "FDA criterion 1306 (High) scoped pre-check: content file "
                        "under an M1-M5 directory has no matching leaf reference in index.xml."
                    ),
                    path=_relative_path(candidate, root),
                    recommendation=(
                        "Confirm this file belongs in the submission. If required, add the correct "
                        "backbone leaf reference; otherwise remove the unintended file. Review the "
                        "official FDA criterion and applicable exceptions before resubmission."
                    ),
                    category="File checks",
                    source="FDA Specifications for eCTD Validation Criteria 4.7 (criterion 1306)",
                    technical_detail=(
                        "Scope: files beneath immediate M1-M5 directories only. "
                        "Sequence-level and UTIL resources are not assessed by this pre-check."
                    ),
                ))
    return findings

def validate_fda_criterion_4(submission_root: str | Path) -> list[Finding]:
    """Independent pre-check for FDA criterion 4: submission contains no files.

    This checks the selected submission root recursively. It does not decide
    whether an otherwise empty package is a valid submission type or gateway
    transaction.
    """
    root = Path(submission_root).resolve()
    try:
        has_file = any(
            path.is_file() and not path.is_symlink()
            for path in root.rglob("*")
        )
    except OSError as exc:
        return [Finding(
            rule_id="FDA-CRIT-0004", severity="WARNING",
            message=f"FDA criterion 4 pre-check could not inspect the submission root: {exc}",
            path=".", recommendation="Check folder permissions and retry.",
        )]
    if has_file:
        return []
    return [Finding(
        rule_id="FDA-CRIT-0004", severity="ERROR",
        message="FDA validation criterion 4 (High): the selected submission contains no files.",
        path=".",
        recommendation="Confirm that the correct submission package root was selected and that the package contains the required submission files.",
        category="FDA validation criterion",
        source="FDA Specifications for eCTD Validation Criteria v4.7",
    )]


def validate_fda_criterion_2(submission_root: str | Path) -> list[Finding]:
    """Independently pre-check FDA eCTD v3.2.2 criterion 2.

    The selected root is expected to contain four-digit sequence folders.
    Each detected sequence folder is checked for its us-regional.xml file.
    This is a local presence check only; it does not validate the XML, DTD,
    sequence metadata, or the FDA submission as a whole.
    """
    root = Path(submission_root).resolve()
    try:
        sequence_dirs = sorted((
            path for path in root.iterdir()
            if path.is_dir() and not path.is_symlink()
            and SEQUENCE_NAME.fullmatch(path.name)
        ), key=lambda path: int(path.name))
    except OSError as exc:
        return [Finding(
            rule_id="FDA-CRIT-0002", severity="WARNING",
            message=f"FDA criterion 2 pre-check could not inspect the submission root: {exc}",
            path=".", recommendation="Check folder permissions and retry the pre-check.",
        )]

    findings: list[Finding] = []
    for sequence_dir in sequence_dirs:
        regional_backbone = sequence_dir / "us-regional.xml"
        if not regional_backbone.is_file():
            findings.append(Finding(
                rule_id="FDA-CRIT-0002", severity="ERROR",
                message=("FDA validation criterion 2 (High): sequence is missing the required us-regional.xml file."),
                path=_relative_path(regional_backbone, root),
                recommendation=("Confirm this is an FDA eCTD v3.2.2 submission using US Regional DTD 3.3, then include the correct us-regional.xml in this sequence."),
            ))
    return findings

def validate_submission(
    root: str | Path,
    xsd_path: str | Path | None = None,
    xsd_target: str | Path | None = None,
    include_fda_criterion_2: bool = False,
    include_eu_m1_precheck: bool = False,
    eu_dtd_path: str | Path | None = None,
    v3_dtd_path: str | Path | None = None,
    stf_dtd_path: str | Path | None = None,
    profile_path: str | Path | None = None,
    execution_log: list[dict[str, str | int]] | None = None,
) -> list[Finding]:
    """Run implemented checks on a submission folder.

    XSD validation is run only when both a local schema and a specific XML
    target are supplied. An optional YAML profile executes registered rules
    and can populate execution_log with a rule-coverage ledger.
    """
    inventory = scan_submission(root)
    selected_profile = load_profile(profile_path) if profile_path is not None else None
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
        # Continue inspecting directories even when the package has no files.
        # Empty sequence folders are meaningful structural findings.
    
    for xml_file in inventory.xml_files:
        findings.extend(validate_xml_file(xml_file, inventory.root))

    # The four-digit sequence/index.xml checks below are specific to the
    # v3.2.2 package model. Do not apply them to a selected v4.0 profile.
    use_v3_package_checks = (
        selected_profile is None or selected_profile.ectd_version == "3.2.2"
    )
    if use_v3_package_checks:
        findings.extend(validate_v3_package(inventory.root))
        if v3_dtd_path is not None:
            findings.extend(validate_v3_index_dtd(inventory.root, v3_dtd_path))
        if stf_dtd_path is not None:
            findings.extend(validate_stf_documents(inventory.root, stf_dtd_path))
        for index_file in inventory.files:
            if index_file.name.lower() == "index.xml":
                findings.extend(_check_leaf_references(index_file, inventory.root))
        findings.extend(_check_sequence_structure(inventory.root, inventory.directories))

    if (
        include_fda_criterion_2
        and (selected_profile is None or selected_profile.ectd_version == "3.2.2")
    ):
        findings.extend(validate_fda_criterion_2(inventory.root))

    if (
        include_eu_m1_precheck
        and (selected_profile is None or selected_profile.ectd_version == "3.2.2")
    ):
        findings.extend(validate_eu_module_1(inventory.root, eu_dtd_path))

    if selected_profile is not None:
        def _eu_presence(context):
            return [
                item for item in validate_eu_module_1(context.submission_root)
                if item.rule_id == "EU-M1-001"
            ]

        def _eu_dtd(context, rule_id):
            selected_dtd = context.options.get("eu_dtd_path")
            if selected_dtd is None:
                return None
            try:
                _load_local_dtd(selected_dtd)
            except (etree.DTDParseError, etree.XMLSyntaxError, OSError) as exc:
                return [Finding(
                    rule_id=rule_id, severity="WARNING",
                    message=f"EU regional DTD conformance was not run because the selected DTD could not be loaded: {exc}",
                    path=str(selected_dtd),
                    recommendation="Correct the selected DTD package and rerun the EU profile.",
                    category="DTD validation setup",
                    source="Selected local EU DTD",
                    technical_detail=str(exc),
                )]
            return [
                item for item in validate_eu_module_1(
                    context.submission_root, selected_dtd
                )
                if item.rule_id == rule_id
            ]

        def _load_dtd(context):
            selected_dtd = context.options.get("eu_dtd_path")
            if selected_dtd is None:
                return None
            try:
                _load_local_dtd(selected_dtd)
            except (etree.DTDParseError, etree.XMLSyntaxError, OSError) as exc:
                return [Finding(
                    rule_id="DTD-001", severity="ERROR",
                    message=f"The selected local EU DTD could not be loaded: {exc}",
                    path=str(selected_dtd),
                    recommendation="Check the DTD syntax and retain all companion modules at their relative paths.",
                    category="DTD package",
                    source="Selected local EU DTD",
                    technical_detail=str(exc),
                )]
            return []

        engine_result = execute_profile(
            selected_profile,
            inventory.root,
            handlers={
                "FDA-CRIT-0002": lambda context: validate_fda_criterion_2(context.submission_root),
                "FDA-CRIT-0004": lambda context: validate_fda_criterion_4(context.submission_root),
                "FDA-CRIT-1306": lambda context: validate_fda_criterion_1306(
                    context.submission_root
                ),
                "EU-M1-001": _eu_presence,
                "DTD-001": _load_dtd,
                "DTD-002": lambda context: _eu_dtd(context, "DTD-002"),
            },
            generic_rule_ids=(
                frozenset({"SEQ-001", "MD5-003"})
                if selected_profile.ectd_version == "3.2.2"
                else frozenset()
            ),
            options={"eu_dtd_path": eu_dtd_path},
        )
        findings.extend(engine_result.findings)
        if execution_log is not None:
            execution_log.extend(item.to_dict() for item in engine_result.executions)
    if xsd_path is not None and xsd_target is None:
        findings.append(
            Finding(
                rule_id="XSD-000",
                severity="INFO",
                message="An XSD was selected, but no XML target was selected. Schema validation was skipped.",
                path=str(xsd_path),
                recommendation="Select the specific XML document that this schema is intended to validate.",
            )
        )
    elif xsd_path is not None and xsd_target is not None:
        findings.extend(validate_xml_against_xsd(xsd_target, xsd_path, inventory.root))

    return findings
