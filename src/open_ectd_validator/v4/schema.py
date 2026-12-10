"""Local-only eCTD v4.0 schema package loading and validation."""

from dataclasses import dataclass
from pathlib import Path

from lxml import etree


@dataclass(frozen=True, slots=True)
class V4SchemaPackage:
    root: Path
    core_schemas: Path
    schemas: Path


def inspect_schema_package(package_root: str | Path) -> V4SchemaPackage:
    """Require both official ICH package directories without renaming them."""
    root = Path(package_root).resolve()
    core = root / "coreschemas"
    schema = root / "schema"
    missing = [name for name, path in (("coreschemas", core), ("schema", schema)) if not path.is_dir()]
    if missing:
        raise ValueError(
            "The v4.0 schema package is incomplete; missing directory: "
            + ", ".join(missing)
        )
    return V4SchemaPackage(root=root, core_schemas=core, schemas=schema)


def _local_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        recover=False,
        huge_tree=False,
    )


def load_v4_schema(schema_file: str | Path) -> etree.XMLSchema:
    """Load an explicitly selected local v4.0 XSD and its local dependencies."""
    path = Path(schema_file).resolve()
    if not path.is_file() or path.suffix.lower() != ".xsd":
        raise ValueError("Select an existing local .xsd schema file.")
    try:
        document = etree.parse(str(path), _local_parser())
        return etree.XMLSchema(document)
    except (OSError, etree.XMLSyntaxError, etree.XMLSchemaParseError) as exc:
        raise ValueError(f"Could not load the local v4.0 schema: {exc}") from exc


def validate_v4_message(xml_file: str | Path, schema: etree.XMLSchema) -> list[str]:
    """Return schema diagnostics for one v4.0 message; never reads v3.2.2 indexes."""
    path = Path(xml_file).resolve()
    try:
        document = etree.parse(str(path), _local_parser())
    except (OSError, etree.XMLSyntaxError) as exc:
        return [f"XML could not be parsed: {exc}"]
    if schema.validate(document):
        return []
    return [entry.message for entry in schema.error_log]
