"""Declarative ICH eCTD v4.0 Appendix 2 validation engine.

The declarative rule catalogue is reconciled against Appendix 2 of ICH
Implementation Guide v1.7. Rules that require regional vocabularies, prior
application history or additional package context remain explicitly conditional.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml
from lxml import etree


@dataclass(frozen=True, slots=True)
class V4RuleDefinition:
    rule_id: str
    category: str
    title: str
    evaluator: str
    source_page: int
    applicability: str
    status: str
    description: str


@dataclass(frozen=True, slots=True)
class V4RuleFinding:
    rule_id: str
    severity: str
    category: str
    message: str
    path: str | None
    source_guide_version: str
    applicability: str


@dataclass(frozen=True, slots=True)
class V4RuleEngineResult:
    rule_pack_id: str
    source_guide_version: str
    target_guide_version: str
    release_verification: str
    schema_validated_separately: bool
    findings: tuple[V4RuleFinding, ...]
    executed_rule_ids: tuple[str, ...]
    skipped_rule_ids: tuple[str, ...]
    partial_rule_ids: tuple[str, ...] = ()
    cv_package_version: str | None = None
    cv_package_sha256: str | None = None

    @property
    def passed(self) -> bool:
        return not self.findings

    @property
    def error_count(self) -> int:
        return len(self.findings)

    @property
    def coverage_status(self) -> str:
        return "partial" if self.skipped_rule_ids or self.partial_rule_ids else "all_catalogued_checks_executed"


def _xml_parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False,
        recover=False, huge_tree=False, remove_comments=True,
    )


def _local(node: etree._Element) -> str:
    return etree.QName(node).localname if isinstance(node.tag, str) else ""


def _children(node: etree._Element, name: str) -> list[etree._Element]:
    return [child for child in node if _local(child) == name]


def _first(node: etree._Element | None, name: str) -> etree._Element | None:
    if node is None:
        return None
    return next(iter(_children(node, name)), None)


def _desc(node: etree._Element | None, name: str) -> list[etree._Element]:
    if node is None:
        return []
    return [item for item in node.iter() if item is not node and _local(item) == name]


def _id_value(node: etree._Element | None) -> str | None:
    if node is None:
        return None
    value = node
    if not (node.get("root") or "").strip():
        item = _first(node, "item")
        if item is not None:
            value = item
    return (value.get("root") or "").strip() or None


def _uuid(value: str | None) -> bool:
    if not value:
        return False
    try:
        return str(uuid.UUID(value)) == value.lower()
    except (ValueError, AttributeError):
        return False


def _oid(value: str | None) -> bool:
    if not value or not re.fullmatch(r"[0-2](?:\.(?:0|[1-9]\d*)){1,}", value):
        return False
    parts = [int(part) for part in value.split(".")]
    return parts[0] == 2 or parts[1] <= 39


def _attr(node: etree._Element | None, name: str) -> str | None:
    return (node.get(name) or "").strip() or None if node is not None else None


def _root_of_id(parent: etree._Element | None) -> str | None:
    return _id_value(_first(parent, "id"))


def _message_components(root: etree._Element) -> tuple[list[etree._Element], etree._Element | None, etree._Element | None]:
    units = _desc(root, "submissionUnit")
    unit = units[0] if units else None
    submission = next(iter(_desc(unit, "submission")), None) if unit is not None else None
    application = next(iter(_desc(unit, "application")), None) if unit is not None else None
    return units, submission, application


def _contexts(unit: etree._Element | None) -> list[etree._Element]:
    return _desc(unit, "contextOfUse")


def _documents(application: etree._Element | None) -> list[etree._Element]:
    return _desc(application, "document")


def _rule_check(evaluator: str, root: etree._Element, unit: etree._Element | None,
                submission: etree._Element | None, application: etree._Element | None,
                submission_root: Path | None) -> list[tuple[str, str | None]]:
    units, _, _ = _message_components(root)
    contexts = _contexts(unit)
    documents = _documents(application)
    failures: list[tuple[str, str | None]] = []

    def fail(message: str, node: etree._Element | None = None) -> None:
        path = None
        if node is not None:
            path = "/" + "/".join(_local(item) for item in node.iterancestors()) + "/" + _local(node)
        failures.append((message, path))

    if evaluator == "submission_unit_count":
        if len(units) != 1: fail(f"Expected exactly one submissionUnit; found {len(units)}.")
    elif evaluator == "submission_unit_id_required":
        if not _root_of_id(unit): fail("submissionUnit.id@root is required.", unit)
    elif evaluator == "submission_unit_id_uuid":
        value = _root_of_id(unit)
        if value and not _uuid(value): fail("submissionUnit.id@root must be a UUID.", _first(unit, "id"))
    elif evaluator == "submission_unit_code_required":
        if not _attr(_first(unit, "code"), "code"): fail("submissionUnit.code@code is required.", unit)
    elif evaluator == "submission_unit_codesystem_required":
        if not _attr(_first(unit, "code"), "codeSystem"): fail("submissionUnit.code@codeSystem is required.", unit)
    elif evaluator == "submission_unit_codesystem_oid":
        value = _attr(_first(unit, "code"), "codeSystem")
        if value and not _oid(value): fail("submissionUnit.code@codeSystem must be a syntactically valid OID.", unit)
    elif evaluator == "submission_codesystem_oid":
        value = _attr(_first(submission, "code"), "codeSystem")
        if value and not _oid(value): fail("Submission.code@codeSystem must be a syntactically valid OID.", submission)
    elif evaluator == "submission_unit_status_active":
        if _attr(_first(unit, "statusCode"), "code") != "active": fail("submissionUnit.statusCode@code must be 'active'.", unit)
    elif evaluator == "submission_unit_context_required":
        if not contexts: fail("At least one Context of Use is required in the submission unit.", unit)
    elif evaluator == "sequence_required":
        components = _children(unit, "componentOf1")
        if not components:
            fail("At least one componentOf1 Submission relationship is required.", unit)
        for comp in components:
            seqs = _desc(comp, "sequenceNumber")
            if len(seqs) != 1 or not _attr(seqs[0], "value"):
                fail("Exactly one componentOf1.sequenceNumber@value is required for each Submission.", comp)
    elif evaluator == "sequence_range":
        for comp in _children(unit, "componentOf1"):
            seqs = _desc(comp, "sequenceNumber")
            raw = _attr(seqs[0], "value") if len(seqs) == 1 else None
            try: value = int(raw or "")
            except ValueError: value = 0
            if not 1 <= value <= 999999:
                fail("Sequence number must be a whole number from 1 through 999999.", seqs[0] if seqs else comp)
    elif evaluator == "priority_required":
        for context in contexts:
            parent = context.getparent()
            priority = next(
                (node for node in parent.iter() if _local(node) == "priorityNumber"),
                None,
            ) if parent is not None else None
            if priority is None or not _attr(priority, "value"):
                fail("Each Context of Use requires a priorityNumber@value.", context)
    elif evaluator == "priority_range":
        for context in contexts:
            parent = context.getparent()
            priority = next(
                (node for node in parent.iter() if _local(node) == "priorityNumber"),
                None,
            ) if parent is not None else None
            raw = _attr(priority, "value")
            try: value = int(raw or "")
            except ValueError: value = 0
            if not 1 <= value <= 999999:
                fail("Context of Use priority number must be a whole number from 1 through 999999.", priority or context)
    elif evaluator == "context_id_required":
        for context in contexts:
            if not _root_of_id(context): fail("Context of Use id@root is required.", context)
    elif evaluator == "context_id_unique":
        seen: set[str] = set()
        for context in contexts:
            value = _root_of_id(context)
            if not value: continue
            if value in seen: fail(f"Duplicate Context of Use id@root: {value}.", context)
            seen.add(value)
            if not (_uuid(value) or (_oid(value) and _attr(_first(context, "id"), "extension"))):
                fail("Context of Use identifier must be a UUID or namespace OID with a local extension.", context)
    elif evaluator == "context_status_required":
        for context in contexts:
            if _first(context, "statusCode") is None:
                fail("Context of Use statusCode is required.", context)
    elif evaluator == "context_status_value":
        for context in contexts:
            value = _attr(_first(context, "statusCode"), "code")
            if value not in {"active", "suspended"}:
                fail("Context of Use statusCode@code must be 'active' or 'suspended'.", context)
    elif evaluator == "related_id_required":
        for context in contexts:
            for related in _desc(context, "relatedContextOfUse"):
                if not _root_of_id(related): fail("relatedContextOfUse.id@root is required.", related)
    elif evaluator == "active_document_reference":
        for context in contexts:
            if _attr(_first(context, "statusCode"), "code") == "active":
                derived = _first(context, "derivedFrom")
                reference = _first(derived, "documentReference") if derived is not None else None
                if not _root_of_id(reference): fail("Active Context of Use requires a Document Reference identifier.", context)
    elif evaluator == "suspended_no_document_reference":
        for context in contexts:
            if _attr(_first(context, "statusCode"), "code") == "suspended":
                derived = _first(context, "derivedFrom")
                reference = _first(derived, "documentReference") if derived is not None else None
                if reference is not None: fail("Suspended Context of Use must not contain a Document Reference.", reference)
    elif evaluator == "keyword_code_required":
        for context in contexts:
            for keyword in _desc(context, "keyword"):
                if not _attr(_first(keyword, "code"), "code"): fail("Each Context of Use keyword requires code@code.", keyword)
    elif evaluator == "keyword_codesystem_required":
        for context in contexts:
            for keyword in _desc(context, "keyword"):
                if not _attr(_first(keyword, "code"), "codeSystem"): fail("Each Context of Use keyword requires code@codeSystem.", keyword)
    elif evaluator == "keyword_codesystem_oid":
        for context in contexts:
            for keyword in _desc(context, "keyword"):
                value = _attr(_first(keyword, "code"), "codeSystem")
                if value and not _oid(value): fail("Keyword codeSystem must be a syntactically valid OID.", keyword)
    elif evaluator == "submission_id_required":
        if not _root_of_id(submission): fail("Submission id.item@root is required.", submission)
    elif evaluator == "submission_id_uuid":
        value = _root_of_id(submission)
        if value and not _uuid(value): fail("Submission id.item@root must be a UUID.", submission)
    elif evaluator == "submission_code_required":
        if not _attr(_first(submission, "code"), "code"): fail("Submission code@code is required.", submission)
    elif evaluator == "submission_codesystem_required":
        if not _attr(_first(submission, "code"), "codeSystem"): fail("Submission code@codeSystem is required.", submission)
    elif evaluator == "application_id_required":
        if not _root_of_id(application): fail("Application id.item@root is required.", application)
    elif evaluator == "application_code_required":
        if not _attr(_first(application, "code"), "code"): fail("Application code@code is required.", application)
    elif evaluator == "application_codesystem_required":
        if not _attr(_first(application, "code"), "codeSystem"): fail("Application code@codeSystem is required.", application)
    elif evaluator == "application_codesystem_oid":
        value = _attr(_first(application, "code"), "codeSystem")
        if value and not _oid(value): fail("Application codeSystem must be a syntactically valid OID.", application)
    elif evaluator == "document_id_required":
        for document in documents:
            if not _root_of_id(document): fail("Document id@root is required.", document)
    elif evaluator == "document_id_uuid":
        for document in documents:
            value = _root_of_id(document)
            if value and not _uuid(value): fail("Document id@root must be a UUID.", document)
    elif evaluator == "document_id_unique":
        seen: set[str] = set()
        for document in documents:
            value = _root_of_id(document)
            if not value: continue
            if value in seen: fail(f"Duplicate Document id@root: {value}.", document)
            seen.add(value)
    elif evaluator == "document_title_required":
        for document in documents:
            title = _first(document, "title")
            if not _attr(title, "value") and not (title is not None and "".join(title.itertext()).strip()):
                fail("Document title@value is required.", document)
    elif evaluator == "document_checksum_valid":
        for document in documents:
            title_update = _attr(_first(document, "title"), "updateMode") == "R"
            if title_update:
                continue
            text_node = _first(document, "text")
            if text_node is None:
                continue
            integrity = _first(text_node, "integrityCheck")
            checksum = (
                (_attr(integrity, "value") or "".join(integrity.itertext()).strip())
                if integrity is not None else ""
            )
            if not checksum:
                continue
            algorithm = (_attr(text_node, "integrityCheckAlgorithm") or "").upper()
            if algorithm == "SHA256" and not re.fullmatch(r"[0-9a-fA-F]{64}", checksum):
                fail("SHA256 integrityCheck must contain exactly 64 hexadecimal characters.", integrity)
            elif algorithm != "SHA256":
                fail("Only SHA256 checksum syntax is currently verified by this independent pre-check.", text_node)
    elif evaluator == "document_checksum_required":
        for document in documents:
            text_node = _first(document, "text")
            if text_node is None: 
                fail("Document text element with integrityCheck is required.", document); continue
            integrity = _first(text_node, "integrityCheck")
            title_update = _attr(_first(document, "title"), "updateMode") == "R"
            if (integrity is None or not (_attr(integrity, "value") or "".join(integrity.itertext()).strip())) and not title_update:
                fail("Document text.integrityCheck checksum is required unless this is a title-only update.", document)
    elif evaluator == "document_path_required":
        for document in documents:
            text_node = _first(document, "text")
            reference = _first(text_node, "reference") if text_node is not None else None
            title_update = _attr(_first(document, "title"), "updateMode") == "R"
            if not _attr(reference, "value") and not title_update:
                fail("Document text.reference@value path is required unless this is a title-only update.", document)
    elif evaluator == "document_path_exists":
        if submission_root is not None:
            base = submission_root.resolve()
            for document in documents:
                text_node = _first(document, "text")
                reference = _first(text_node, "reference") if text_node is not None else None
                raw = _attr(reference, "value")
                if not raw: continue
                unresolved = base / raw
                cursor = base
                has_symlink = False
                for part in Path(raw).parts:
                    if part in {"", "."}:
                        continue
                    cursor = cursor / part
                    if cursor.is_symlink():
                        has_symlink = True
                        break
                if has_symlink:
                    fail("Referenced document path must not traverse a symbolic link.", reference); continue
                candidate = unresolved.resolve()
                try: candidate.relative_to(base)
                except ValueError:
                    fail("Document path escapes the selected submission root.", reference); continue
                if not candidate.is_file():
                    fail(f"Referenced document file does not exist as a regular local file: {raw}.", reference)
    elif evaluator == "sequence_single_value":
        for comp in _children(unit, "componentOf1"):
            sequence_numbers = _desc(comp, "sequenceNumber")
            if len(sequence_numbers) != 1 or not _attr(sequence_numbers[0], "value"):
                fail("Exactly one sequenceNumber value is required for each Submission.", comp)
    elif evaluator == "priority_single_value":
        for context in contexts:
            parent = context.getparent()
            priorities = [node for node in parent.iter() if _local(node) == "priorityNumber"] if parent is not None else []
            if len(priorities) != 1 or not _attr(priorities[0], "value"):
                fail("Each Context of Use must have exactly one priorityNumber value.", context)
    elif evaluator == "keyword_definition_code_required":
        for definition in _desc(application, "keywordDefinition"):
            code = _first(definition, "code")
            if not _attr(code, "code"):
                fail("Keyword Definition code@code is required.", definition)
    elif evaluator == "keyword_definition_value_code_required":
        for definition in _desc(application, "keywordDefinition"):
            value = _first(definition, "value")
            items = _children(value, "item") if value is not None else []
            if not items or any(not _attr(item, "code") for item in items):
                fail("Each Keyword Definition value.item requires code@code.", definition)
    elif evaluator == "keyword_definition_value_required":
        for definition in _desc(application, "keywordDefinition"):
            if _first(definition, "value") is None:
                fail("Keyword Definition value is required.", definition)
    elif evaluator == "keyword_definition_single_item":
        for definition in _desc(application, "keywordDefinition"):
            value = _first(definition, "value")
            items = _children(value, "item") if value is not None else []
            if len(items) != 1:
                fail(f"Keyword Definition value must contain exactly one item; found {len(items)}.", definition)
    elif evaluator == "keyword_definition_display_name_required":
        for definition in _desc(application, "keywordDefinition"):
            value = _first(definition, "value")
            items = _children(value, "item") if value is not None else []
            for item in items:
                display = _first(item, "displayName")
                if not _attr(display, "value"):
                    fail("Keyword Definition value.item.displayName@value is required.", item)
    elif evaluator == "context_keyword_type_unique":
        for context in contexts:
            seen: set[tuple[str | None, str]] = set()
            for keyword in _desc(context, "keyword"):
                keyword_code = _first(keyword, "code")
                code = _attr(keyword_code, "code")
                if not code:
                    continue
                type_key = (_attr(keyword_code, "codeSystem"), code)
                if type_key in seen:
                    fail(f"Keyword Type {type_key[1]} from code system {type_key[0]} is repeated for one Context of Use.", keyword)
                seen.add(type_key)
    elif evaluator == "study_id_title_format":
        for definition in _desc(application, "keywordDefinition"):
            code = _attr(_first(definition, "code"), "code")
            if code != "ich_keyword_type_8":
                continue
            value = _first(definition, "value")
            items = _children(value, "item") if value is not None else []
            for item in items:
                display = _attr(_first(item, "displayName"), "value")
                if display and not re.fullmatch(r".+_\$.+", display):
                    fail("Study Id and Study Title displayName must follow studyID_$studyTitle.", item)
    elif evaluator == "context_codesystem_oid":
        for context in contexts:
            code = _first(context, "code")
            value = _attr(code, "codeSystem")
            if not value or not _oid(value):
                fail("Context of Use codeSystem must be present and be a syntactically valid OID.", context)
    elif evaluator == "document_referenced_by_context":
        referenced = set()
        for context in contexts:
            derived = _first(context, "derivedFrom")
            reference = _first(derived, "documentReference") if derived is not None else None
            value = _root_of_id(reference)
            if value:
                referenced.add(value)
        for document in documents:
            title_update = _attr(_first(document, "title"), "updateMode") == "R"
            text_update = _attr(_first(document, "text"), "updateMode") == "R"
            document_update = _attr(document, "updateMode") == "R"
            if title_update or text_update or document_update:
                continue
            value = _root_of_id(document)
            if value and value not in referenced:
                fail(f"New Document {value} is not referenced by a Context of Use in this submission unit.", document)
    elif evaluator == "keyword_definition_codesystem_oid":
        for definition in _desc(application, "keywordDefinition"):
            code = _first(definition, "code")
            value = _attr(code, "codeSystem")
            if not value or not _oid(value):
                fail("Keyword Definition codeSystem must be present and be a syntactically valid OID.", definition)
    elif evaluator == "document_replace_update_exclusive":
        for document in documents:
            if _attr(document, "updateMode") != "R":
                continue
            text_node = _first(document, "text")
            if text_node is None:
                continue
            if (
                _attr(text_node, "integrityCheckAlgorithm")
                or _first(text_node, "integrityCheck") is not None
                or _first(text_node, "reference") is not None
            ):
                fail("Document updateMode='R' must not include concurrent text integrity or reference updates.", document)
    elif evaluator == "document_reference_resolves":
        known = {_root_of_id(document) for document in documents}
        for context in contexts:
            derived = _first(context, "derivedFrom")
            reference = _first(derived, "documentReference") if derived is not None else None
            value = _root_of_id(reference)
            if value and value not in known and not value.startswith("2.16.840.1.113883.3.989.2.2.1.13.1#"):
                fail(f"Context of Use Document Reference does not resolve in this message or recognised forward-compatibility namespace: {value}.", reference)
    else:
        raise ValueError(f"Unknown v4 rule evaluator: {evaluator}")
    return failures


def load_v4_rule_catalog(path: str | Path | None = None) -> tuple[dict[str, Any], tuple[V4RuleDefinition, ...]]:
    catalog_path = Path(path) if path else Path(__file__).resolve().parents[1] / "data" / "v4_ich_appendix2_rules.yaml"
    try:
        payload = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"Could not load ICH v4.0 rule catalogue: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("rules"), list):
        raise ValueError("ICH v4.0 rule catalogue must contain a rules list.")
    rules: list[V4RuleDefinition] = []
    seen: set[str] = set()
    for item in payload["rules"]:
        if not isinstance(item, dict):
            raise ValueError("Each ICH v4.0 rule must be a mapping.")
        rule_id = str(item.get("rule_id", "")).strip()
        evaluator = str(item.get("evaluator", "")).strip()
        if not rule_id or rule_id in seen:
            raise ValueError(f"Missing or duplicate ICH v4.0 rule ID: {rule_id!r}.")
        if item.get("status") not in {"implemented", "partial", "not_implemented", "requires_regional_data", "requires_history", "requires_submission_root", "requires_schema_package"}:
            raise ValueError(f"Invalid implementation status for {rule_id}.")
        seen.add(rule_id)
        rules.append(V4RuleDefinition(
            rule_id=rule_id,
            category=str(item.get("category", "Business Rule")),
            title=str(item.get("title", rule_id)),
            evaluator=evaluator,
            source_page=int(item.get("source_page", 0)),
            applicability=str(item.get("applicability", "harmonized")),
            status=str(item["status"]),
            description=str(item.get("description", "")),
        ))
    return payload, tuple(rules)


def validate_v4_ich_rules(
    xml_file: str | Path,
    *,
    target_implementation_guide_version: str,
    submission_root: str | Path | None = None,
    catalog_path: str | Path | None = None,
    schema_file: str | Path | None = None,
    schema_package_root: str | Path | None = None,
    cv_package_file: str | Path | None = None,
) -> V4RuleEngineResult:
    """Execute the configured ICH Appendix 2 checks.

    The rule pack records its own source guide version and release verification
    status. The operator-selected target version is never used to relabel
    older source text as a verified current rule set.
    """
    payload, rules = load_v4_rule_catalog(catalog_path)
    path = Path(xml_file)
    source_version = str(payload.get("source_guide_version", "unknown"))
    pack_id = str(payload.get("rule_pack_id", "ICH-v4-Appendix-2"))
    release_status = str(payload.get("release_verification", "unverified"))

    try:
        root = etree.parse(str(path), _xml_parser()).getroot()
    except (OSError, etree.XMLSyntaxError) as exc:
        finding = V4RuleFinding(
            "eCTD4-001", "error", "Schema",
            f"Message is not well-formed XML 1.0: {exc}", str(path),
            source_version, "all messages",
        )
        return V4RuleEngineResult(
            pack_id, source_version, target_implementation_guide_version,
            release_status, False, (finding,), ("eCTD4-001",), (), (),
        )

    if (schema_file is None) != (schema_package_root is None):
        raise ValueError("Provide both schema_file and schema_package_root, or neither.")

    schema_validated = False
    schema_findings: list[V4RuleFinding] = []
    if schema_file is not None and schema_package_root is not None:
        from .schema import load_v4_schema, validate_v4_message
        selected_schema = load_v4_schema(schema_file, package_root=schema_package_root)
        schema_errors = validate_v4_message(path, selected_schema)
        schema_validated = True
        for detail in schema_errors:
            schema_findings.append(V4RuleFinding(
                "eCTD4-002", "error", "Schema",
                f"Message is not valid against the selected ICH RPS schema: {detail}",
                str(path), source_version, "selected local ICH schema package",
            ))

    cv_package = None
    if cv_package_file is not None:
        from .ich_cv_package import load_ich_cv_package
        cv_package = load_ich_cv_package(str(cv_package_file))

    units, submission, application = _message_components(root)
    unit = units[0] if units else None
    findings: list[V4RuleFinding] = list(schema_findings)
    executed: list[str] = ["eCTD4-001"]
    skipped: list[str] = []
    partial: list[str] = []
    package_rule_ids = {
        "eCTD4-051", "eCTD4-059", "eCTD4-060", "eCTD4-061",
        "eCTD4-062", "eCTD4-063", "eCTD4-064", "eCTD4-065",
        "eCTD4-066", "eCTD4-067", "eCTD4-074",
    }

    for rule in rules:
        if rule.rule_id in {"eCTD4-001", "eCTD4-002"} or rule.rule_id in package_rule_ids:
            continue
        cv_executable_rule_ids = {
            "eCTD4-032", "eCTD4-053", "eCTD4-055", "eCTD4-075",
            "eCTD4-079", "eCTD4-081", "eCTD4-083",
        }
        if rule.status not in {"implemented", "partial"}:
            if not (cv_package is not None and rule.rule_id in cv_executable_rule_ids):
                skipped.append(rule.rule_id)
            continue
        if rule.status == "partial":
            partial.append(rule.rule_id)
        failures = _rule_check(
            rule.evaluator, root, unit, submission, application,
            Path(submission_root).resolve() if submission_root is not None else None,
        )
        executed.append(rule.rule_id)
        for message_text, xml_path in failures:
            findings.append(V4RuleFinding(
                rule.rule_id, "error", rule.category, message_text, xml_path,
                source_version, rule.applicability,
            ))

    if cv_package is not None:
        from .ich_cv_package import validate_ich_cv_message
        cv_findings = validate_ich_cv_message(root, cv_package)
        for rule_id in ("eCTD4-032", "eCTD4-053", "eCTD4-055", "eCTD4-075", "eCTD4-079", "eCTD4-081", "eCTD4-083"):
            executed.append(rule_id)
        partial.extend(("eCTD4-032", "eCTD4-055", "eCTD4-079", "eCTD4-081", "eCTD4-083"))
        for item in cv_findings:
            findings.append(V4RuleFinding(
                item.rule_id, "error", "Controlled Vocabulary", item.message,
                item.path, source_version,
                f"ICH CV package {cv_package.package_version}; vocabulary {item.vocabulary_id or 'selected ICH code system'} v{item.vocabulary_version or 'unknown'}",
            ))

    if schema_validated:
        executed.append("eCTD4-002")
    else:
        skipped.append("eCTD4-002")

    if submission_root is not None:
        from .package_validation import validate_v4_submission_package
        package_findings = validate_v4_submission_package(submission_root, path)
        executed.extend(sorted(package_rule_ids))
        for item in package_findings:
            findings.append(V4RuleFinding(
                item.rule_id, item.severity, item.category, item.message,
                item.path, source_version, "selected submission package root",
            ))
    else:
        skipped.extend(sorted(package_rule_ids))

    return V4RuleEngineResult(
        rule_pack_id=pack_id,
        source_guide_version=source_version,
        target_guide_version=target_implementation_guide_version,
        release_verification=release_status,
        schema_validated_separately=schema_validated,
        findings=tuple(findings),
        executed_rule_ids=tuple(dict.fromkeys(executed)),
        skipped_rule_ids=tuple(dict.fromkeys(skipped)),
        partial_rule_ids=tuple(dict.fromkeys(partial)),
        cv_package_version=cv_package.package_version if cv_package is not None else None,
        cv_package_sha256=cv_package.package_sha256 if cv_package is not None else None,
    )
