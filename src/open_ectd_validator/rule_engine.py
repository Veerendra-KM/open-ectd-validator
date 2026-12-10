"""Profile-driven regulatory rule execution with explicit coverage reporting.

Only application-registered handlers and the allow-listed declarative predicate
language can execute. Profile YAML never contains executable Python.
"""
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Mapping

from .models import Finding
from .profiles import ProfileRule, ValidationProfile, load_profile


@dataclass(frozen=True, slots=True)
class RuleContext:
    submission_root: Path
    profile: ValidationProfile
    options: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class RuleExecution:
    rule_id: str
    title: str
    status: str
    execution_mode: str
    finding_count: int
    detail: str

    def to_dict(self) -> dict[str, str | int]:
        return {
            "rule_id": self.rule_id, "title": self.title, "status": self.status,
            "execution_mode": self.execution_mode, "finding_count": self.finding_count,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class RuleEngineResult:
    profile_id: str
    findings: tuple[Finding, ...]
    executions: tuple[RuleExecution, ...]

    @property
    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.executions:
            counts[item.status] = counts.get(item.status, 0) + 1
        return counts


RuleHandler = Callable[[RuleContext], list[Finding] | None]


def _source_for_rule(profile: ValidationProfile, rule: ProfileRule) -> str:
    if not rule.source_ids:
        return f"{profile.authority} | profile {profile.profile_id}"
    source = profile.sources[rule.source_ids[0]]
    return f"{source['title']} | {source['version']} | {source['url']}"


def _with_provenance(finding: Finding, profile: ValidationProfile,
                     rule: ProfileRule) -> Finding:
    return replace(
        finding,
        source=finding.source or _source_for_rule(profile, rule),
        category=finding.category or (
            "Regulatory rule" if rule.regulatory_criterion else "Generic rule"
        ),
    )


def _declarative_handler(rule: ProfileRule) -> RuleHandler | None:
    if rule.executable_rule is None:
        return None
    definition = rule.executable_rule
    rule_id = rule.rule_id
    title = rule.title
    regulatory = rule.regulatory_criterion

    def run(context: RuleContext) -> list[Finding]:
        from .regression_lab import evaluate_executable_rule
        outcome = evaluate_executable_rule(definition, context.submission_root)
        if not outcome["triggered"]:
            return []
        return [Finding(
            rule_id=rule_id,
            severity=definition.get("severity", "ERROR"),
            message=definition.get("message", title),
            path=definition["predicate"]["path"],
            recommendation=definition.get("recommendation"),
            category="Regulatory rule" if regulatory else "Generic rule",
        )]
    return run


def _execute_handler(rule: ProfileRule, handler: RuleHandler, context: RuleContext,
                     loaded: ValidationProfile, findings: list[Finding],
                     executions: list[RuleExecution], mode: str) -> None:
    try:
        produced = handler(context)
        if produced is None:
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "skipped_missing_configuration", mode, 0,
                "The rule requires local configuration that was not supplied.",
            ))
            return
        if not isinstance(produced, list) or any(not isinstance(item, Finding) for item in produced):
            raise TypeError("Rule handlers must return a list of Finding objects or None.")
        findings.extend(_with_provenance(item, loaded, rule) for item in produced)
        executions.append(RuleExecution(
            rule.rule_id, rule.title, "executed", mode, len(produced),
            "Rule handler executed. A zero-finding result applies only to this check and fixture.",
        ))
    except Exception as exc:
        findings.append(Finding(
            rule_id="ENGINE-001", severity="WARNING",
            message=f"Rule handler {rule.rule_id} could not complete: {exc}",
            path=".",
            recommendation="Review local profile configuration and diagnostics; do not interpret this rule as passed.",
            category="Rule engine", source="Open eCTD Validator rule engine",
            technical_detail=f"{type(exc).__name__}: {exc}",
        ))
        executions.append(RuleExecution(
            rule.rule_id, rule.title, "failed", mode, 1,
            f"Handler failed: {type(exc).__name__}: {exc}",
        ))


def execute_profile(
    profile: ValidationProfile | str | Path,
    submission_root: str | Path,
    *,
    handlers: Mapping[str, RuleHandler] | None = None,
    generic_rule_ids: frozenset[str] = frozenset(),
    options: Mapping[str, object] | None = None,
) -> RuleEngineResult:
    """Execute registered rules and safe declarative rules with a coverage ledger."""
    loaded = load_profile(profile) if isinstance(profile, (str, Path)) else profile
    context = RuleContext(
        submission_root=Path(submission_root).resolve(),
        profile=loaded, options=dict(options or {}),
    )
    registered = handlers or {}
    findings: list[Finding] = []
    executions: list[RuleExecution] = []

    for rule in loaded.rules:
        handler = registered.get(rule.rule_id)
        mode = "generic_precheck" if rule.status == "implemented_generic" else "independent_precheck"
        if handler is None and rule.executable_rule is not None:
            handler = _declarative_handler(rule)
            mode = "declarative_profile"

        if rule.status == "implemented_generic":
            if handler is not None:
                _execute_handler(rule, handler, context, loaded, findings, executions, mode)
            elif rule.rule_id in generic_rule_ids:
                executions.append(RuleExecution(
                    rule.rule_id, rule.title, "executed", "generic_pipeline", 0,
                    "Covered by the generic validation pipeline.",
                ))
            else:
                executions.append(RuleExecution(
                    rule.rule_id, rule.title, "skipped_no_handler", "none", 0,
                    "Profile marks this rule implemented, but no handler is registered.",
                ))
            continue

        if rule.status != "implemented_independent_precheck":
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "skipped_not_implemented", "none", 0,
                f"Profile status is {rule.status}; no validation result is claimed.",
            ))
            continue

        if handler is None:
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "skipped_no_handler", "none", 0,
                "No executable handler is registered for this rule.",
            ))
            continue
        _execute_handler(rule, handler, context, loaded, findings, executions, mode)

    return RuleEngineResult(
        profile_id=loaded.profile_id, findings=tuple(findings),
        executions=tuple(executions),
    )
