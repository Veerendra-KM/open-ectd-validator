"""Profile-driven regulatory rule execution with explicit coverage reporting.

The engine never evaluates YAML expressions or imports code from a profile.
Only Python handlers registered by the application can execute. Unimplemented,
planned, reference-only, and unconfigured rules are reported as skipped.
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
            "rule_id": self.rule_id,
            "title": self.title,
            "status": self.status,
            "execution_mode": self.execution_mode,
            "finding_count": self.finding_count,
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


def _with_provenance(
    finding: Finding, profile: ValidationProfile, rule: ProfileRule
) -> Finding:
    return replace(
        finding,
        source=finding.source or _source_for_rule(profile, rule),
        category=finding.category or (
            "Regulatory rule" if rule.regulatory_criterion else "Generic rule"
        ),
    )


def execute_profile(
    profile: ValidationProfile | str | Path,
    submission_root: str | Path,
    *,
    handlers: Mapping[str, RuleHandler] | None = None,
    generic_rule_ids: frozenset[str] = frozenset(),
    options: Mapping[str, object] | None = None,
) -> RuleEngineResult:
    """Execute only registered, implemented rules and return a coverage ledger.

    Implemented generic rules listed in generic_rule_ids are covered by the
    generic validation pipeline, which runs before this engine. Independent
    regulatory checks require an explicitly registered handler. A handler may
    return None when required local configuration was not supplied.
    """
    loaded = load_profile(profile) if isinstance(profile, (str, Path)) else profile
    context = RuleContext(
        submission_root=Path(submission_root).resolve(),
        profile=loaded,
        options=dict(options or {}),
    )
    registered = handlers or {}
    findings: list[Finding] = []
    executions: list[RuleExecution] = []

    for rule in loaded.rules:
        if rule.status == "implemented_generic":
            handler = registered.get(rule.rule_id)
        if handler is None and rule.executable_rule is not None:
            definition = rule.executable_rule

            def handler(ctx: RuleContext, executable=definition) -> list[Finding]:
                from .regression_lab import evaluate_executable_rule
                outcome = evaluate_executable_rule(executable, ctx.submission_root)
                if not outcome["triggered"]:
                    return []
                return [Finding(
                    rule_id=rule.rule_id,
                    severity=executable.get("severity", "ERROR"),
                    message=executable.get("message", rule.title),
                    path=executable["predicate"]["path"],
                    recommendation=executable.get("recommendation"),
                    category="Regulatory rule" if rule.regulatory_criterion else "Generic rule",
                )]
            if handler is not None:
                try:
                    produced = handler(context)
                    if produced is None:
                        executions.append(RuleExecution(
                            rule.rule_id, rule.title, "skipped_missing_configuration",
                            "generic_precheck", 0,
                            "The rule requires local configuration that was not supplied.",
                        ))
                        continue
                    if not isinstance(produced, list) or any(
                        not isinstance(item, Finding) for item in produced
                    ):
                        raise TypeError("Rule handlers must return a list of Finding objects or None.")
                    findings.extend(_with_provenance(item, loaded, rule) for item in produced)
                    executions.append(RuleExecution(
                        rule.rule_id, rule.title, "executed",
                        "generic_precheck", len(produced),
                        "Registered generic pre-check executed.",
                    ))
                except Exception as exc:
                    findings.append(Finding(
                        rule_id="ENGINE-001", severity="WARNING",
                        message=f"Rule handler {rule.rule_id} could not complete: {exc}",
                        path=".",
                        recommendation="Review the local profile configuration; do not interpret this rule as passed.",
                        category="Rule engine",
                        source="Open eCTD Validator rule engine",
                        technical_detail=f"{type(exc).__name__}: {exc}",
                    ))
                    executions.append(RuleExecution(
                        rule.rule_id, rule.title, "failed",
                        "generic_precheck", 1,
                        f"Handler failed: {type(exc).__name__}: {exc}",
                    ))
            elif rule.rule_id in generic_rule_ids:
                executions.append(RuleExecution(
                    rule.rule_id, rule.title, "executed",
                    "generic_pipeline", 0,
                    "Covered by the generic validation pipeline.",
                ))
            else:
                executions.append(RuleExecution(
                    rule.rule_id, rule.title, "skipped_no_handler",
                    "none", 0,
                    "Profile marks this rule implemented, but no engine handler is registered.",
                ))
            continue

        if rule.status != "implemented_independent_precheck":
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "skipped_not_implemented",
                "none", 0,
                f"Profile status is {rule.status}; no validation result is claimed.",
            ))
            continue

        handler = registered.get(rule.rule_id)
        if handler is None:
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "skipped_no_handler",
                "none", 0,
                "No executable handler is registered for this rule.",
            ))
            continue

        try:
            produced = handler(context)
            if produced is None:
                executions.append(RuleExecution(
                    rule.rule_id, rule.title, "skipped_missing_configuration",
                    "independent_precheck", 0,
                    "The rule requires local configuration that was not supplied.",
                ))
                continue
            if not isinstance(produced, list) or any(
                not isinstance(item, Finding) for item in produced
            ):
                raise TypeError("Rule handlers must return a list of Finding objects or None.")
            findings.extend(_with_provenance(item, loaded, rule) for item in produced)
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "executed",
                "independent_precheck", len(produced),
                "Registered local pre-check executed; this is not a certification of compliance.",
            ))
        except Exception as exc:
            findings.append(Finding(
                rule_id="ENGINE-001",
                severity="WARNING",
                message=f"Rule handler {rule.rule_id} could not complete: {exc}",
                path=".",
                recommendation="Review the local profile configuration and diagnostic details; do not interpret this rule as passed.",
                category="Rule engine",
                source="Open eCTD Validator rule engine",
                technical_detail=f"{type(exc).__name__}: {exc}",
            ))
            executions.append(RuleExecution(
                rule.rule_id, rule.title, "failed",
                "independent_precheck", 1,
                f"Handler failed: {type(exc).__name__}: {exc}",
            ))

    return RuleEngineResult(
        profile_id=loaded.profile_id,
        findings=tuple(findings),
        executions=tuple(executions),
    )
