"""Authority-specific eCTD v4.0 rule registry."""

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True, slots=True)
class V4Rule:
    rule_id: str
    authority: str
    region: str
    specification_version: str
    title: str
    status: str = "not_implemented"


class V4RuleRegistry:
    """Resolve v4.0 rules only by explicit authority/region/version keys."""

    def __init__(self, rules: Iterable[V4Rule] = ()) -> None:
        self._rules: dict[tuple[str, str, str, str], V4Rule] = {}
        for rule in rules:
            self.register(rule)

    def register(self, rule: V4Rule) -> None:
        key = (
            rule.authority.casefold(),
            rule.region.casefold(),
            rule.specification_version,
            rule.rule_id,
        )
        if key in self._rules:
            raise ValueError(f"Duplicate v4.0 rule registration: {rule.rule_id}")
        self._rules[key] = rule

    def get_rules(self, authority: str, region: str, version: str) -> tuple[V4Rule, ...]:
        key = (authority.casefold(), region.casefold(), version)
        return tuple(
            rule for rule_key, rule in self._rules.items()
            if rule_key[:3] == key
        )
