"""Load and validate transparent YAML validation-profile manifests.

Profiles describe scope and rule coverage. Loading a profile does not imply
that every listed regulatory criterion is implemented.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class ProfileRule:
    rule_id: str
    title: str
    status: str
    regulatory_criterion: bool
    description: str
    source_ids: tuple[str, ...]
    executable_rule: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class ValidationProfile:
    profile_id: str
    name: str
    authority: str
    ectd_version: str
    module_1_version: str
    description: str
    sources: dict[str, dict[str, str]]
    rules: tuple[ProfileRule, ...]


_ALLOWED_STATUSES = {"implemented_generic", "implemented_independent_precheck", "partial_infrastructure", "planned", "not_implemented", "reference_only"}


def load_profile(path: str | Path) -> ValidationProfile:
    """Load a profile YAML file and reject incomplete or unsafe structures."""
    profile_path = Path(path)
    try:
        raw: Any = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError(f"Could not load validation profile: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Profile document must contain a YAML mapping.")

    required = ("profile_id", "name", "authority", "ectd_version",
                "module_1_version", "description", "sources", "rules")
    missing = [key for key in required if key not in raw]
    if missing:
        raise ValueError(f"Profile is missing required fields: {', '.join(missing)}")

    sources = raw["sources"]
    rules_data = raw["rules"]
    if not isinstance(sources, dict) or not isinstance(rules_data, list):
        raise ValueError("Profile sources must be a mapping and rules must be a list.")

    normalized_sources: dict[str, dict[str, str]] = {}
    for source_id, source in sources.items():
        if not isinstance(source_id, str) or not isinstance(source, dict):
            raise ValueError("Each source must be a named mapping.")
        if not all(isinstance(source.get(key), str) and source[key].strip()
                   for key in ("title", "version", "url")):
            raise ValueError(f"Source {source_id!r} requires title, version, and url.")
        normalized_sources[source_id] = {
            "title": source["title"], "version": source["version"], "url": source["url"]
        }

    rules: list[ProfileRule] = []
    seen_ids: set[str] = set()
    for item in rules_data:
        if not isinstance(item, dict):
            raise ValueError("Each profile rule must be a mapping.")
        fields = ("rule_id", "title", "status", "regulatory_criterion",
                  "description", "source_ids")
        if any(field not in item for field in fields):
            raise ValueError("Each profile rule requires rule_id, title, status, "
                             "regulatory_criterion, description, and source_ids.")
        rule_id = item["rule_id"]
        if not isinstance(rule_id, str) or not rule_id.strip() or rule_id in seen_ids:
            raise ValueError("Rule IDs must be non-empty and unique within a profile.")
        if item["status"] not in _ALLOWED_STATUSES:
            raise ValueError(f"Unsupported status for rule {rule_id}: {item['status']!r}")
        if not isinstance(item["regulatory_criterion"], bool):
            raise ValueError(f"regulatory_criterion for {rule_id} must be boolean.")
        source_ids = item["source_ids"]
        if not isinstance(source_ids, list) or any(
            source_id not in normalized_sources for source_id in source_ids
        ):
            raise ValueError(f"Rule {rule_id} references an unknown source.")
        if not isinstance(item["title"], str) or not isinstance(item["description"], str):
            raise ValueError(f"Rule {rule_id} title and description must be text.")
        seen_ids.add(rule_id)
        executable_rule = item.get("executable_rule")
        if executable_rule is not None:
            from .regression_lab import validate_executable_rule
            executable_errors = validate_executable_rule(executable_rule)
            if executable_errors:
                raise ValueError(f"Executable rule {rule_id} is invalid: {'; '.join(executable_errors)}")
            if executable_rule.get("rule_id", rule_id) != rule_id:
                raise ValueError(f"Executable rule ID does not match profile rule {rule_id}.")
        rules.append(ProfileRule(
            rule_id=rule_id,
            title=item["title"],
            status=item["status"],
            regulatory_criterion=item["regulatory_criterion"],
            description=item["description"],
            source_ids=tuple(source_ids),
            executable_rule=executable_rule,
        ))

    for field in ("profile_id", "name", "authority", "ectd_version",
                  "module_1_version", "description"):
        if not isinstance(raw[field], str) or not raw[field].strip():
            raise ValueError(f"Profile field {field!r} must be non-empty text.")

    return ValidationProfile(
        profile_id=raw["profile_id"],
        name=raw["name"],
        authority=raw["authority"],
        ectd_version=raw["ectd_version"],
        module_1_version=raw["module_1_version"],
        description=raw["description"],
        sources=normalized_sources,
        rules=tuple(rules),
    )
