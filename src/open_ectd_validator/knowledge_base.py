"""Read-only API for the curated regulatory rule knowledge base.

The catalogue is explanatory metadata. It does not execute validation rules
or replace the authority's current implementation guides and specifications.
"""
from __future__ import annotations

from copy import deepcopy
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml


def load_knowledge_base(path: str | Path | None = None) -> dict[str, Any]:
    """Load and structurally validate the packaged YAML knowledge base."""
    try:
        if path is None:
            text = files("open_ectd_validator").joinpath(
                "data", "regulatory_knowledge_base.yaml"
            ).read_text(encoding="utf-8")
        else:
            text = Path(path).read_text(encoding="utf-8")
        data = yaml.safe_load(text)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError(f"Could not load regulatory knowledge base: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Knowledge base must be a YAML mapping.")
    required = {
        "knowledge_base_version", "sources", "terms", "ctd_modules",
        "lifecycle_operations", "criteria", "authority_terminology",
        "rule_relationships",
    }
    missing = required - data.keys()
    if missing:
        raise ValueError(f"Knowledge base is missing sections: {', '.join(sorted(missing))}")
    if not isinstance(data["sources"], dict):
        raise ValueError("Knowledge base sources must be a mapping.")
    for section in ("terms", "ctd_modules", "lifecycle_operations", "criteria",
                    "authority_terminology", "rule_relationships"):
        if not isinstance(data[section], list):
            raise ValueError(f"Knowledge base section {section!r} must be a list.")

    source_ids = set(data["sources"])
    def validate_source_references(value: Any, location: str) -> None:
        if isinstance(value, dict):
            unknown = set(value.get("source_ids", [])) - source_ids
            if unknown:
                raise ValueError(
                    f"Unknown source IDs in {location}: {', '.join(sorted(unknown))}"
                )
            for key, child in value.items():
                validate_source_references(child, f"{location}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                validate_source_references(child, f"{location}[{index}]")

    for section in ("terms", "ctd_modules", "lifecycle_operations", "criteria",
                    "authority_terminology", "rule_relationships"):
        if any(not isinstance(item, dict) for item in data[section]):
            raise ValueError(f"Every entry in {section!r} must be a mapping.")
        validate_source_references(data[section], section)

    _require_unique(data["terms"], "id", "terms")
    _require_unique(data["ctd_modules"], "id", "ctd_modules")
    _require_unique(data["lifecycle_operations"], "id", "lifecycle_operations")
    _require_unique(data["criteria"], "id", "criteria")
    _require_unique(data["rule_relationships"], "rule_id", "rule_relationships")
    term_ids = {item["id"] for item in data["terms"]}
    module_ids = {item["id"] for item in data["ctd_modules"]}
    criterion_ids = {item["id"] for item in data["criteria"]}
    for relationship in data["rule_relationships"]:
        if set(relationship.get("term_ids", [])) - term_ids:
            raise ValueError(f"Rule relationship {relationship['rule_id']} references an unknown term.")
        if set(relationship.get("module_ids", [])) - module_ids:
            raise ValueError(f"Rule relationship {relationship['rule_id']} references an unknown CTD module.")
        if relationship.get("criterion_id") not in criterion_ids:
            raise ValueError(f"Rule relationship {relationship['rule_id']} references an unknown criterion.")
    return data


def _require_unique(items: list[dict], key: str, section: str) -> None:
    values = [item.get(key) for item in items]
    if any(not isinstance(value, str) or not value for value in values):
        raise ValueError(f"Every {section} entry requires a non-empty {key}.")
    if len(values) != len(set(values)):
        raise ValueError(f"{section} contains duplicate {key} values.")


def get_term(term_id: str, knowledge_base: dict | None = None) -> dict | None:
    data = knowledge_base or load_knowledge_base()
    return deepcopy(next((item for item in data["terms"] if item["id"] == term_id), None))


def search_terms(query: str, knowledge_base: dict | None = None) -> list[dict]:
    """Search preferred terms, aliases, definitions and authority vocabulary."""
    data = knowledge_base or load_knowledge_base()
    needle = query.casefold().strip()
    if not needle:
        return []
    matches = []
    for item in data["terms"]:
        haystack = " ".join([
            item.get("id", ""), item.get("preferred_term", ""),
            item.get("definition", ""), " ".join(item.get("aliases", [])),
        ]).casefold()
        if needle in haystack:
            matches.append(deepcopy(item))
    for authority in data["authority_terminology"]:
        for term in authority.get("terms", []):
            haystack = " ".join([authority.get("authority", ""), term.get("term", ""),
                                 term.get("definition", "")]).casefold()
            if needle in haystack:
                matches.append({
                    "id": f"{authority['authority'].upper().replace(' ', '_')}::{term['term']}",
                    "preferred_term": term["term"],
                    "definition": term["definition"],
                    "scope": "authority_dependent",
                    "authority": authority["authority"],
                    "source_ids": term.get("source_ids", []),
                })
    return matches


def get_module(module_id: str, knowledge_base: dict | None = None) -> dict | None:
    data = knowledge_base or load_knowledge_base()
    return deepcopy(next((item for item in data["ctd_modules"] if item["id"] == module_id), None))


def get_lifecycle_operation(operation: str, version: str = "3.2.2",
                            knowledge_base: dict | None = None) -> dict | None:
    """Resolve an operation only within the requested eCTD version."""
    data = knowledge_base or load_knowledge_base()
    normalized = operation.casefold().strip()
    return deepcopy(next((
        item for item in data["lifecycle_operations"]
        if item["version"] == version and item["operation"].casefold() == normalized
    ), None))


def get_criterion(criterion_id: str, authority: str = "FDA",
                  knowledge_base: dict | None = None) -> dict | None:
    data = knowledge_base or load_knowledge_base()
    return deepcopy(next((
        item for item in data["criteria"]
        if item["criterion_id"] == str(criterion_id)
        and item["authority"].casefold() == authority.casefold()
    ), None))


def get_rule_relationship(rule_id: str, knowledge_base: dict | None = None) -> dict | None:
    data = knowledge_base or load_knowledge_base()
    return deepcopy(next((item for item in data["rule_relationships"]
                          if item["rule_id"] == rule_id), None))
