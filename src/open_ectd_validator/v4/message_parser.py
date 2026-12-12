"""Parser for the ICH eCTD v4.0 HL7 RPS message structure.

The adapter maps the published controlActProcess/subject/submissionUnit,
Context of Use, Document Reference and Document structures. It deliberately
does not interpret regional Module 1 business rules.
"""
from __future__ import annotations

from pathlib import Path

from lxml import etree

from .models import (
    V4ContextOfUse,
    V4DocumentReference,
    V4Identifier,
    V4KeywordDefinition,
    V4KeywordValue,
    V4Message,
    V4SubmissionUnit,
)
from .schema import load_v4_schema, validate_v4_message


def _parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False,
    )


def _local(element: etree._Element) -> str:
    return etree.QName(element).localname


def _children(element: etree._Element, name: str) -> list[etree._Element]:
    return [child for child in element if isinstance(child.tag, str) and _local(child) == name]


def _first_child(element: etree._Element, name: str) -> etree._Element | None:
    values = _children(element, name)
    return values[0] if values else None


def _descendants(element: etree._Element, name: str) -> list[etree._Element]:
    return [
        node for node in element.iter()
        if node is not element and isinstance(node.tag, str) and _local(node) == name
    ]


def _identifier(element: etree._Element | None) -> V4Identifier | None:
    if element is None:
        return None
    # HL7 identifiers may be represented directly as id@root or as
    # id/item@root. Application identifiers commonly use the latter form.
    value = element
    if not (element.get("root") or "").strip():
        item = _first_child(element, "item")
        if item is not None:
            value = item
    root = (value.get("root") or "").strip()
    extension = (value.get("extension") or "").strip() or None
    return V4Identifier(root=root, extension=extension) if root else None


def _element_identifier(element: etree._Element) -> V4Identifier | None:
    return _identifier(_first_child(element, "id"))


def _code(element: etree._Element | None) -> tuple[str | None, str | None]:
    if element is None:
        return None, None
    return (
        (element.get("code") or "").strip() or None,
        (element.get("codeSystem") or "").strip() or None,
    )


def _text_child(element: etree._Element, name: str) -> str | None:
    child = _first_child(element, name)
    if child is None:
        return None
    value = (child.get("value") or "".join(child.itertext())).strip()
    return value or None


def _number_value(element: etree._Element | None) -> int | None:
    if element is None:
        return None
    raw = (element.get("value") or "".join(element.itertext())).strip()
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _document_records(application: etree._Element | None, unit_id: str) -> tuple[V4DocumentReference, ...]:
    if application is None:
        return ()
    records: list[V4DocumentReference] = []
    for document in _descendants(application, "document"):
        identifier = _element_identifier(document)
        if identifier is None:
            continue
        text_node = _first_child(document, "text")
        file_path = None
        checksum = None
        checksum_algorithm = None
        media_type = None
        language = None
        if text_node is not None:
            media_type = text_node.get("mediaType")
            language = text_node.get("language")
            checksum_algorithm = text_node.get("integrityCheckAlgorithm")
            reference = _first_child(text_node, "reference")
            if reference is not None:
                location = (reference.get("value") or "").strip()
                if location:
                    file_path = Path(location)
            integrity = _first_child(text_node, "integrityCheck")
            if integrity is not None:
                checksum = (integrity.get("value") or "".join(integrity.itertext())).strip() or None
        records.append(V4DocumentReference(
            document_id=identifier.key,
            file_path=file_path,
            checksum=checksum,
            checksum_algorithm=checksum_algorithm,
            identifier=identifier,
            title=_text_child(document, "title"),
            media_type=media_type,
            language=language,
            source_submission_unit=unit_id,
        ))
    return tuple(records)


def _context_keywords(context: etree._Element) -> dict[str, str]:
    values: dict[str, str] = {}
    for keyword in _descendants(context, "keyword"):
        code, code_system = _code(_first_child(keyword, "code"))
        if code:
            values[f"{code_system or ''}|{code}"] = code
    return values


def _keyword_definition_records(application: etree._Element | None) -> tuple[V4KeywordDefinition, ...]:
    if application is None:
        return ()
    records: list[V4KeywordDefinition] = []
    for definition in _descendants(application, "keywordDefinition"):
        code, code_system = _code(_first_child(definition, "code"))
        status_node = _first_child(definition, "statusCode")
        status = (status_node.get("code") or "").strip() if status_node is not None else None
        value_node = _first_child(definition, "value")
        values: list[V4KeywordValue] = []
        if value_node is not None:
            for item in _children(value_node, "item"):
                item_code, item_system = _code(item)
                display_node = _first_child(item, "displayName")
                display = (
                    (display_node.get("value") or "".join(display_node.itertext())).strip()
                    if display_node is not None else None
                )
                values.append(V4KeywordValue(
                    code=item_code,
                    code_system=item_system,
                    display_name=display or None,
                ))
        records.append(V4KeywordDefinition(
            code=code,
            code_system=code_system,
            status_code=status,
            values=tuple(values),
        ))
    return tuple(records)


def _context_records(unit: etree._Element) -> tuple[V4ContextOfUse, ...]:
    records: list[V4ContextOfUse] = []
    for context in _descendants(unit, "contextOfUse"):
        identifier = _element_identifier(context)
        code, code_system = _code(_first_child(context, "code"))
        status_node = _first_child(context, "statusCode")
        status = (status_node.get("code") if status_node is not None else None) or ""
        context_component = context.getparent()
        priority_node = (
            _first_child(context_component, "priorityNumber")
            if context_component is not None and _local(context_component) == "component"
            else None
        )
        priority = (
            priority_node.get("value") or "".join(priority_node.itertext()).strip() or None
        ) if priority_node is not None else None

        document_reference_id = None
        derived_from = _first_child(context, "derivedFrom")
        if derived_from is not None:
            document_reference = _first_child(derived_from, "documentReference")
            document_identifier = _element_identifier(document_reference) if document_reference is not None else None
            if document_identifier:
                document_reference_id = document_identifier.key

        related_ids: list[str] = []
        for related in _descendants(context, "relatedContextOfUse"):
            related_identifier = _element_identifier(related)
            if related_identifier:
                related_ids.append(related_identifier.key)

        records.append(V4ContextOfUse(
            context_of_use_id=identifier.key if identifier else "",
            document_reference_id=document_reference_id,
            code=code,
            code_system=code_system,
            keywords=_context_keywords(context),
            status_code=status.strip().lower(),
            priority_number=priority,
            related_context_of_use_ids=tuple(related_ids),
            identifier=identifier,
        ))
    return tuple(records)


def parse_v4_message(
    xml_file: str | Path,
    *,
    implementation_guide_version: str | None = None,
) -> V4Message:
    """Parse a v4.0 XML message securely into normalized domain models.

    Schema validation is a separate prerequisite: callers must select the
    correct official ICH and regional packages before treating a message as
    validated.
    """
    path = Path(xml_file).resolve()
    try:
        root = etree.parse(str(path), _parser()).getroot()
    except (OSError, etree.XMLSyntaxError) as exc:
        raise ValueError(f"Could not parse eCTD v4.0 XML message: {exc}") from exc

    unit_nodes = _descendants(root, "submissionUnit")
    if not unit_nodes:
        raise ValueError("No submissionUnit element was found in the v4.0 message.")
    unit = unit_nodes[0]
    unit_identifier = _element_identifier(unit)
    unit_id = unit_identifier.key if unit_identifier else ""
    component_of1 = _first_child(unit, "componentOf1")
    sequence_element = _first_child(component_of1, "sequenceNumber") if component_of1 is not None else None
    sequence_number = _number_value(sequence_element)
    unit_code, _unit_code_system = _code(_first_child(unit, "code"))

    application_nodes = _descendants(unit, "application")
    application = application_nodes[0] if application_nodes else None
    application_identifier = _element_identifier(application) if application is not None else None
    application_id = application_identifier.key if application_identifier else ""

    message_identifier = _element_identifier(root)
    message_id = message_identifier.key if message_identifier else path.stem

    metadata = {
        "root_element": _local(root),
        "namespace": etree.QName(root).namespace or "",
        "source_filename": path.name,
    }
    return V4Message(
        message_id=message_id,
        application_id=application_id,
        submission_unit=V4SubmissionUnit(
            submission_unit_id=unit_id,
            submission_unit_type=unit_code,
            sequence_number=sequence_number,
            context_of_use=_context_records(unit),
            document_references=_document_records(application, unit_id),
            submission_unit_type_code_system=_unit_code_system,
        ),
        source_xml=path,
        metadata=metadata,
        implementation_guide_version=implementation_guide_version,
        keyword_definitions=_keyword_definition_records(application),
    )


def validate_and_parse_v4_message(
    xml_file: str | Path,
    schema_file: str | Path,
    package_root: str | Path,
    *,
    implementation_guide_version: str,
    required_implementation_guide_version: str,
) -> V4Message:
    """Require an exact declared IG release, validate against selected XSD, parse."""
    if implementation_guide_version != required_implementation_guide_version:
        raise ValueError(
            "The selected schema release does not match the required ICH "
            f"Implementation Guide version {required_implementation_guide_version}."
        )
    schema = load_v4_schema(schema_file, package_root=package_root)
    errors = validate_v4_message(xml_file, schema)
    if errors:
        raise ValueError("The XML message failed selected-schema validation: " + "; ".join(errors))
    return parse_v4_message(
        xml_file, implementation_guide_version=implementation_guide_version
    )
