"""Hardened local eCTD v4.0 ICH schema-package inspection and validation.

The official ICH package must retain its coreschemas and message-schema directory (published archives may name it schema/ or multicacheschemas/).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lxml import etree


@dataclass(frozen=True, slots=True)
class V4SchemaPackage:
    root: Path
    core_schemas: Path
    schemas: Path
    xsd_files: tuple[Path, ...]
    package_sha256: str


def _local_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False,
    )


def _check_schema_dependency_tree(entry_file: Path, package_root: Path) -> None:
    """Preflight every XSD include/import/redefine before libxml schema compilation."""
    visited: set[Path] = set()
    pending = [entry_file.resolve()]
    xsd_namespace = "http://www.w3.org/2001/XMLSchema"

    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        try:
            current.relative_to(package_root)
        except ValueError as exc:
            raise ValueError(f"Schema dependency escapes package root: {current}") from exc
        if current.is_symlink() or not current.is_file():
            raise ValueError(f"Schema dependency is missing or unsafe: {current}")
        try:
            document = etree.parse(str(current), _local_parser())
        except (OSError, etree.XMLSyntaxError) as exc:
            raise ValueError(f"Could not inspect schema dependency {current}: {exc}") from exc

        for node in document.xpath(
            "//*[namespace-uri()=$ns and local-name()=$name]",
            ns=xsd_namespace, name="include",
        ) + document.xpath(
            "//*[namespace-uri()=$ns and local-name()=$name]",
            ns=xsd_namespace, name="import",
        ) + document.xpath(
            "//*[namespace-uri()=$ns and local-name()=$name]",
            ns=xsd_namespace, name="redefine",
        ):
            location = (node.get("schemaLocation") or "").strip()
            if not location:
                if etree.QName(node).localname == "import" and not node.get("namespace"):
                    raise ValueError("XSD import has neither schemaLocation nor namespace.")
                continue
            parsed = urlsplit(location)
            if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
                raise ValueError(f"Network or non-local schema dependency is prohibited: {location}")
            raw = unquote(parsed.path)
            if not raw or Path(raw).is_absolute():
                raise ValueError(f"Absolute or empty schema dependency is prohibited: {location}")
            unresolved = current.parent / raw
            cursor = current.parent
            for part in Path(raw).parts:
                if part in {"", "."}:
                    continue
                cursor = cursor / part
                if cursor.is_symlink():
                    raise ValueError(f"Symlinked schema dependency is prohibited: {location}")
            dependency = unresolved.resolve()
            try:
                dependency.relative_to(package_root)
            except ValueError as exc:
                raise ValueError(f"Schema dependency escapes package root: {location}") from exc
            if not dependency.is_file():
                raise ValueError(f"Local schema dependency is missing: {location}")
            pending.append(dependency)


def inspect_schema_package(package_root: str | Path) -> V4SchemaPackage:
    """Inspect an extracted ICH package and preserve its required directory layout."""
    supplied_root = Path(package_root)
    if supplied_root.is_symlink():
        raise ValueError("The schema package root must not be a symbolic link.")
    root = supplied_root.resolve()
    core = root / "coreschemas"
    schema_candidates = (root / "schema", root / "multicacheschemas")
    schema = next(
        (candidate for candidate in schema_candidates if candidate.is_dir() and not candidate.is_symlink()),
        None,
    )
    missing = []
    if not core.is_dir() or core.is_symlink():
        missing.append("coreschemas")
    if schema is None:
        missing.append("schema or multicacheschemas")
    if missing:
        raise ValueError(
            "The v4.0 schema package is incomplete; missing or unsafe directory: "
            + ", ".join(missing)
        )
    xsd_files = tuple(sorted(
        path for folder in (core, schema)
        for path in folder.rglob("*.xsd")
        if path.is_file() and not path.is_symlink()
    ))
    if not xsd_files:
        raise ValueError("No local XSD files were found in coreschemas/ or the message-schema directory.")
    for path in xsd_files:
        try:
            path.resolve().relative_to(root)
        except ValueError as exc:
            raise ValueError(f"Schema file escapes package root: {path}") from exc
    digest = hashlib.sha256()
    for path in xsd_files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\\0")
        digest.update(path.read_bytes())
        digest.update(b"\\0")
    return V4SchemaPackage(root, core, schema, xsd_files, digest.hexdigest())


def load_v4_schema(
    schema_file: str | Path,
    package_root: str | Path | None = None,
) -> etree.XMLSchema:
    """Load one explicitly selected XSD and its local dependencies."""
    supplied_path = Path(schema_file)
    if supplied_path.is_symlink():
        raise ValueError("The selected schema file must not be a symbolic link.")
    path = supplied_path.resolve()
    if not path.is_file() or path.suffix.lower() != ".xsd":
        raise ValueError("Select an existing local .xsd schema file.")
    root = Path(package_root).resolve() if package_root is not None else path.parent
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("Selected schema is outside the permitted package root.") from exc
    try:
        _check_schema_dependency_tree(path, root)
        document = etree.parse(str(path), _local_parser())
        return etree.XMLSchema(document)
    except (OSError, etree.XMLSyntaxError, etree.XMLSchemaParseError) as exc:
        raise ValueError(f"Could not load the local v4.0 schema: {exc}") from exc


def validate_v4_message(xml_file: str | Path, schema: etree.XMLSchema) -> list[str]:
    """Validate one v4.0 XML message; no v3.2.2 index assumptions are applied."""
    path = Path(xml_file).resolve()
    try:
        document = etree.parse(str(path), _local_parser())
    except (OSError, etree.XMLSyntaxError) as exc:
        return [f"XML could not be parsed: {exc}"]
    if schema.validate(document):
        return []
    return [entry.message for entry in schema.error_log]


def validate_v4_message_with_package(
    xml_file: str | Path,
    schema_file: str | Path,
    package_root: str | Path,
) -> list[str]:
    """Load the selected package schema securely, then validate a message."""
    try:
        schema = load_v4_schema(schema_file, package_root=package_root)
    except ValueError as exc:
        return [str(exc)]
    return validate_v4_message(xml_file, schema)
