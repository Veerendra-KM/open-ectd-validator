"""Hardened local eCTD v4.0 ICH schema-package inspection and validation.

The official ICH package must retain its coreschemas and schema directories.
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


class _PackageResolver(etree.Resolver):
    """Resolve schema imports/includes within one trusted local package root."""

    def __init__(self, package_root: Path, entry_file: Path | None = None) -> None:
        super().__init__()
        self.package_root = package_root.resolve()
        self.entry_file = entry_file.resolve() if entry_file is not None else None

    def resolve(self, url, pubid, context):
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc:
            raise OSError(f"Network schema dependency is prohibited: {url}")
        raw_path = unquote(parsed.path)
        if self.entry_file is not None and Path(raw_path).resolve() == self.entry_file:
            return self.resolve_filename(str(self.entry_file), context)
        if not raw_path or Path(raw_path).is_absolute():
            raise OSError(f"Absolute or empty schema dependency is prohibited: {url}")
        base_url = getattr(context, "url", None)
        if base_url and base_url.startswith("file://"):
            base_dir = Path(unquote(urlsplit(base_url).path)).parent
        elif base_url:
            base_dir = Path(base_url).parent
        else:
            base_dir = self.package_root
        unresolved = base_dir / raw_path
        cursor = base_dir
        for part in Path(raw_path).parts:
            if part in {"", "."}:
                continue
            cursor = cursor / part
            if cursor.is_symlink():
                raise OSError(f"Symlinked schema dependency is prohibited: {url}")
        candidate = unresolved.resolve()
        try:
            candidate.relative_to(self.package_root)
        except ValueError as exc:
            raise OSError(f"Schema dependency escapes package root: {url}") from exc
        if not candidate.is_file():
            raise OSError(f"Local schema dependency is missing: {url}")
        return self.resolve_filename(str(candidate), context)


def _local_parser(
    package_root: Path | None = None,
    entry_file: Path | None = None,
) -> etree.XMLParser:
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False,
    )
    if package_root is not None:
        parser.resolvers.add(_PackageResolver(package_root, entry_file))
    return parser


def inspect_schema_package(package_root: str | Path) -> V4SchemaPackage:
    """Inspect an extracted ICH package and preserve its required directory layout."""
    supplied_root = Path(package_root)
    if supplied_root.is_symlink():
        raise ValueError("The schema package root must not be a symbolic link.")
    root = supplied_root.resolve()
    core = root / "coreschemas"
    schema = root / "schema"
    missing = [
        name for name, path in (("coreschemas", core), ("schema", schema))
        if not path.is_dir() or path.is_symlink()
    ]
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
        raise ValueError("No local XSD files were found in coreschemas/ or schema/.")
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
        document = etree.parse(str(path), _local_parser(root, entry_file=path))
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
