"""Import and execute the official ICH eCTD v4.0 CV package.

The package importer reads the nested Genericode archive without extracting
untrusted paths. Vocabulary identity, version, OID and code status come from
the Genericode documents, not filenames alone.
"""
from __future__ import annotations

import hashlib
import io
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Mapping

from lxml import etree

from .controlled_vocabulary import V4VocabularyRegistry, Vocabulary


EXPECTED_CODE_LISTS = {
    "ich-context-of-use",
    "ich-context-of-use-status",
    "ich-document",
    "ich-duration",
    "ich-keyword-definition-type",
    "ich-route-of-administration-for-non-clinical-study",
    "ich-species-for-non-clinical-study",
    "ich-type-of-control",
    "ich-study-group-order",
    "ich-xml-types",
}

# Field semantics transcribed from the v1.0.3 workbook. Regional code systems
# are deliberately not inferred from these ICH-only mappings.
ICH_FIELD_MAPPINGS = {
    "context_of_use_code": {
        "xpath": "submissionUnit/component/contextOfUse/code",
        "vocabulary": "ich-context-of-use",
        "rule_ids": ["eCTD4-075", "eCTD4-079", "eCTD4-081"],
    },
    "keyword_definition_type": {
        "xpath": "application/referencedBy/keywordDefinition/code",
        "vocabulary": "ich-keyword-definition-type",
        "rule_ids": ["eCTD4-053", "eCTD4-079", "eCTD4-083"],
    },
    "context_keyword": {
        "xpath": "contextOfUse/referencedBy/keyword/code",
        "vocabulary": "codeSystem OID selected by the message",
        "rule_ids": ["eCTD4-032", "eCTD4-079"],
    },
    "keyword_definition_value": {
        "xpath": "keywordDefinition/value/item/code",
        "vocabulary": "codeSystem OID selected by the message",
        "rule_ids": ["eCTD4-055", "eCTD4-079"],
    },
    "context_of_use_status": {
        "xpath": "contextOfUse/statusCode",
        "vocabulary": "ich-context-of-use-status",
        "rule_ids": ["eCTD4-023", "eCTD4-079"],
    },
}


@dataclass(frozen=True, slots=True)
class ICHCVPackage:
    package_version: str
    workbook_version: str
    package_sha256: str
    workbook_sha256: str
    genericode_archive_sha256: str
    registry: V4VocabularyRegistry
    vocabularies: tuple[Vocabulary, ...]
    source_files: tuple[str, ...]

    @property
    def by_oid(self) -> Mapping[str, Vocabulary]:
        return {
            item.code_system_oid: item
            for item in self.vocabularies
            if item.code_system_oid
        }

    def manifest(self) -> dict[str, object]:
        return {
            "package_version": self.package_version,
            "workbook_version": self.workbook_version,
            "package_sha256": self.package_sha256,
            "workbook_sha256": self.workbook_sha256,
            "genericode_archive_sha256": self.genericode_archive_sha256,
            "vocabulary_count": len(self.vocabularies),
            "vocabularies": [
                {
                    "id": item.vocabulary_id,
                    "version": item.version,
                    "oid": item.code_system_oid,
                    "code_count": len(item.codes),
                    "active_count": sum(
                        1 for code in item.codes
                        if not item.statuses.get(code)
                        or item.statuses[code].strip().lower() == "active"
                    ),
                    "source_file": item.source_file,
                    "source_sha256": item.source_sha256,
                }
                for item in self.vocabularies
            ],
            "source_files": list(self.source_files),
        }


@dataclass(frozen=True, slots=True)
class ICHCVFinding:
    rule_id: str
    message: str
    path: str
    code: str | None = None
    code_system_oid: str | None = None
    vocabulary_id: str | None = None
    vocabulary_version: str | None = None


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_members(archive: zipfile.ZipFile) -> None:
    for item in archive.infolist():
        path = PurePosixPath(item.filename)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Unsafe path in CV package archive: {item.filename}")
        if item.flag_bits & 0x1:
            raise ValueError(f"Encrypted CV package member is not supported: {item.filename}")


def _parse_genericode(payload: bytes, source_name: str) -> Vocabulary | None:
    try:
        root = etree.fromstring(
            payload,
            parser=etree.XMLParser(
                resolve_entities=False, no_network=True,
                load_dtd=False, recover=False, huge_tree=False,
            ),
        )
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"Invalid Genericode XML {source_name}: {exc}") from exc

    if etree.QName(root).localname != "CodeList":
        return None

    def text_at(node: etree._Element, expression: str) -> str | None:
        values = node.xpath(expression)
        return str(values[0]).strip() if values and str(values[0]).strip() else None

    identification = root.xpath(".//*[local-name()='Identification']")[0]
    vocabulary_id = text_at(identification, "./*[local-name()='ShortName']/text()")
    version = text_at(identification, "./*[local-name()='Version']/text()")
    oid = text_at(identification, "./*[local-name()='CanonicalVersionUri']/text()")
    if not vocabulary_id or not version:
        raise ValueError(f"Genericode file lacks ShortName or Version: {source_name}")

    rows = root.xpath(".//*[local-name()='SimpleCodeList']/*[local-name()='Row']")
    if not rows:
        raise ValueError(f"No Genericode rows found in {source_name}")

    codes: set[str] = set()
    labels: dict[str, str] = {}
    statuses: dict[str, str] = {}
    for row in rows:
        values: dict[str, str] = {}
        for value in row.xpath("./*[local-name()='Value']"):
            column = value.get("ColumnRef")
            text = value.xpath("string(./*[local-name()='SimpleValue'])")
            if column and text.strip():
                values[column] = text.strip()
        code = values.get("code", "")
        if not code:
            continue
        if code in codes:
            raise ValueError(f"Duplicate code {code!r} in {source_name}")
        codes.add(code)
        if values.get("description"):
            labels[code] = values["description"]
        if values.get("status"):
            statuses[code] = values["status"]

    if not codes:
        raise ValueError(f"No code values found in {source_name}")
    return Vocabulary(
        vocabulary_id=vocabulary_id,
        version=version,
        codes=frozenset(codes),
        labels=labels,
        source_file=source_name,
        source_sha256=_sha256(payload),
        code_system_oid=oid if oid and oid.lower() != "na" else None,
        statuses=statuses,
    )


def load_ich_cv_package(
    package_file: str,
    *,
    package_version: str = "1.0.3",
) -> ICHCVPackage:
    """Load the official CV ZIP and its nested Genericode ZIP locally."""
    from pathlib import Path

    path = Path(package_file).resolve()
    if not path.is_file() or path.suffix.lower() != ".zip":
        raise ValueError("Select the local ICH CV package ZIP.")
    package_bytes = path.read_bytes()
    try:
        outer = zipfile.ZipFile(io.BytesIO(package_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("The selected ICH CV package is not a valid ZIP archive.") from exc
    with outer:
        _safe_members(outer)
        members = {PurePosixPath(name).name: name for name in outer.namelist() if not name.endswith("/")}
        workbook_name = "ICH_eCTDv4_0_CV_v7.xlsx"
        genericode_name = "Genericode.zip"
        readme_name = "ReadMe_eCTD v4_0_CV_Package_v1.0.3.pdf"
        missing = [name for name in (workbook_name, genericode_name, readme_name) if name not in members]
        if missing:
            raise ValueError("CV package is missing required artifact(s): " + ", ".join(missing))
        workbook_bytes = outer.read(members[workbook_name])
        genericode_bytes = outer.read(members[genericode_name])

    try:
        inner = zipfile.ZipFile(io.BytesIO(genericode_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("The nested Genericode.zip is not a valid ZIP archive.") from exc

    vocabularies: list[Vocabulary] = []
    source_files: list[str] = []
    with inner:
        _safe_members(inner)
        for name in inner.namelist():
            if name.endswith("/") or not name.lower().endswith(".xml"):
                continue
            payload = inner.read(name)
            vocabulary = _parse_genericode(payload, PurePosixPath(name).name)
            if vocabulary is not None:
                vocabularies.append(vocabulary)
                source_files.append(PurePosixPath(name).name)

    found = {item.vocabulary_id for item in vocabularies}
    missing_lists = sorted(EXPECTED_CODE_LISTS - found)
    if missing_lists:
        raise ValueError("CV package is missing expected ICH code list(s): " + ", ".join(missing_lists))
    if len(found) != len(vocabularies):
        raise ValueError("Duplicate Genericode ShortName values were found in the CV package.")

    # The package filename is not treated as proof of release. The selected
    # release is explicit and fingerprints preserve the exact imported bytes.
    workbook_version = "7.0" if workbook_name in members else "unknown"
    registry = V4VocabularyRegistry(vocabularies)
    return ICHCVPackage(
        package_version=package_version,
        workbook_version=workbook_version,
        package_sha256=_sha256(package_bytes),
        workbook_sha256=_sha256(workbook_bytes),
        genericode_archive_sha256=_sha256(genericode_bytes),
        registry=registry,
        vocabularies=tuple(sorted(vocabularies, key=lambda item: item.vocabulary_id)),
        source_files=tuple(sorted(source_files)),
    )


def validate_ich_cv_message(root: etree._Element, package: ICHCVPackage) -> tuple[ICHCVFinding, ...]:
    """Validate ICH code values and active status where the message OID maps.

    Unknown OIDs are left to the selected regional vocabulary profile.
    This routine does not infer a vocabulary from a code value alone.
    """
    findings: list[ICHCVFinding] = []
    by_oid = package.by_oid
    expected = {item.vocabulary_id: item for item in package.vocabularies}
    keyword_type_vocab = expected.get("ich-keyword-definition-type")
    study_id_title_keyword_present = any(
        isinstance(item.tag, str)
        and etree.QName(item).localname == "code"
        and item.get("code") == "ich_keyword_type_8"
        and item.get("codeSystem") == (keyword_type_vocab.code_system_oid if keyword_type_vocab else None)
        and item.getparent() is not None
        and etree.QName(item.getparent()).localname == "keywordDefinition"
        for item in root.iter()
    )

    for node in root.iter():
        if not isinstance(node.tag, str):
            continue
        name = etree.QName(node).localname
        if name == "code" and node.get("code") and node.get("codeSystem"):
            oid = node.get("codeSystem", "").strip()
            ancestors = [etree.QName(item).localname for item in node.iterancestors() if isinstance(item.tag, str)]
            parent = ancestors[0] if ancestors else ""
            code = node.get("code", "").strip()
            path = "/" + "/".join(reversed(ancestors)) + "/" + name

            if parent == "contextOfUse":
                expected_vocabulary = expected.get("ich-context-of-use")
                rule_id = "eCTD4-075"
                study_order = expected.get("ich-study-group-order")
                if (
                    study_order is not None
                    and oid == study_order.code_system_oid
                    and study_id_title_keyword_present
                ):
                    expected_vocabulary = study_order
                if expected_vocabulary is None:
                    continue
                if oid != expected_vocabulary.code_system_oid:
                    if oid in by_oid:
                        findings.append(ICHCVFinding(
                            "eCTD4-081",
                            f"Context of Use codeSystem OID does not match the selected ICH vocabulary OID {expected_vocabulary.code_system_oid}.",
                            path, code, oid, expected_vocabulary.vocabulary_id, expected_vocabulary.version,
                        ))
                    # An unrecognised OID may be regional or sender-defined.
                    continue
            elif parent == "keywordDefinition":
                rule_id = "eCTD4-053"
                expected_vocabulary = expected.get("ich-keyword-definition-type")
                if expected_vocabulary is None:
                    continue
                if oid != expected_vocabulary.code_system_oid:
                    if oid in by_oid:
                        findings.append(ICHCVFinding(
                            "eCTD4-083",
                            f"Keyword Definition codeSystem OID does not match the selected ICH vocabulary OID {expected_vocabulary.code_system_oid}.",
                            path, code, oid, expected_vocabulary.vocabulary_id, expected_vocabulary.version,
                        ))
                    # An unrecognised OID may be regional or sender-defined.
                    continue
            else:
                expected_vocabulary = by_oid.get(oid)
                if expected_vocabulary is None:
                    # Unknown OIDs may belong to regional or sender-defined vocabularies.
                    continue
                if "keywordDefinition" in ancestors:
                    rule_id = "eCTD4-055"
                elif parent == "keyword":
                    rule_id = "eCTD4-032"
                else:
                    rule_id = "eCTD4-079"

            if code not in expected_vocabulary.codes:
                findings.append(ICHCVFinding(
                    rule_id=rule_id,
                    message=f"Code is not present in ICH vocabulary {expected_vocabulary.vocabulary_id} version {expected_vocabulary.version}.",
                    path=path,
                    code=code,
                    code_system_oid=oid,
                    vocabulary_id=expected_vocabulary.vocabulary_id,
                    vocabulary_version=expected_vocabulary.version,
                ))
            else:
                code_status = expected_vocabulary.statuses.get(code, "").strip().lower()
                if code_status and code_status != "active":
                    findings.append(ICHCVFinding(
                        rule_id="eCTD4-079",
                        message=f"Code is present but its status is '{expected_vocabulary.statuses[code]}' in vocabulary version {expected_vocabulary.version}.",
                        path=path,
                        code=code,
                        code_system_oid=oid,
                        vocabulary_id=expected_vocabulary.vocabulary_id,
                        vocabulary_version=expected_vocabulary.version,
                    ))

        elif name == "statusCode":
            parent = node.getparent()
            if parent is None or etree.QName(parent).localname != "contextOfUse":
                continue
            code = (node.get("code") or "").strip()
            status_vocab = expected.get("ich-context-of-use-status")
            if status_vocab is not None:
                result = package.registry.validate(status_vocab.vocabulary_id, code, status_vocab.version)
                if result is not None:
                    ancestors = [etree.QName(item).localname for item in node.iterancestors() if isinstance(item.tag, str)]
                    findings.append(ICHCVFinding(
                        rule_id="eCTD4-023",
                        message=result.message,
                        path="/" + "/".join(reversed(ancestors)) + "/statusCode",
                        code=code,
                        vocabulary_id=status_vocab.vocabulary_id,
                        vocabulary_version=status_vocab.version,
                    ))

    return tuple(findings)
