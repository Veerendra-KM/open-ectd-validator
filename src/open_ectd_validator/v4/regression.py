"""Version-pinned regression runner for eCTD v4.0 XML fixtures."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .lifecycle import analyze_v4_relationships, validate_v4_history_rules
from .message_parser import parse_v4_message
from .schema import inspect_schema_package, load_v4_schema, validate_v4_message


@dataclass(frozen=True, slots=True)
class V4RegressionCaseResult:
    fixture_id: str
    passed: bool
    schema_valid: bool
    expected_schema_valid: bool
    actual_relationship_rule_ids: tuple[str, ...] = ()
    expected_relationship_rule_ids: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    schema_diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class V4HistoryRegressionCaseResult:
    history_id: str
    passed: bool
    actual_rule_ids: tuple[str, ...] = ()
    expected_rule_ids: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    schema_diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class V4RegressionSuiteResult:
    implementation_guide_version: str
    schema_package_sha256: str
    cases: tuple[V4RegressionCaseResult, ...]
    history_cases: tuple[V4HistoryRegressionCaseResult, ...] = ()

    @property
    def passed(self) -> bool:
        all_cases = self.cases + self.history_cases
        return bool(all_cases) and all(case.passed for case in all_cases)

    @property
    def passed_count(self) -> int:
        return sum(case.passed for case in self.cases) + sum(case.passed for case in self.history_cases)

    @property
    def failed_count(self) -> int:
        return sum(not case.passed for case in self.cases) + sum(not case.passed for case in self.history_cases)


def run_v4_regression_suite(
    manifest_file: str | Path,
    schema_file: str | Path,
    package_root: str | Path,
    *,
    selected_implementation_guide_version: str,
) -> V4RegressionSuiteResult:
    """Run fixture expectations against one explicitly selected local XSD release.

    The manifest pins the ICH IG version expected by the fixture set. The
    official schema package remains operator-supplied and is fingerprinted;
    the fingerprint does not authenticate its origin.
    """
    manifest_path = Path(manifest_file).resolve()
    try:
        manifest: Any = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"Could not load v4.0 regression manifest: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("Regression manifest must be a YAML mapping.")
    expected_version = str(manifest.get("implementation_guide_version", "")).strip()
    if not expected_version:
        raise ValueError("Regression manifest must pin implementation_guide_version.")
    if selected_implementation_guide_version != expected_version:
        raise ValueError(
            "Regression fixture release mismatch: manifest requires ICH IG "
            f"{expected_version}, selected package is declared as "
            f"{selected_implementation_guide_version}."
        )
    fixtures = manifest.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("Regression manifest must contain at least one fixture.")

    package = inspect_schema_package(package_root)
    schema = load_v4_schema(schema_file, package_root=package.root)
    results: list[V4RegressionCaseResult] = []
    manifest_root = manifest_path.parent.resolve()

    for fixture in fixtures:
        if not isinstance(fixture, dict):
            raise ValueError("Each regression fixture entry must be a mapping.")
        fixture_id = str(fixture.get("id", "")).strip()
        relative_path = str(fixture.get("path", "")).strip()
        if not fixture_id or not relative_path:
            raise ValueError("Each regression fixture requires id and path.")
        candidate_path = manifest_root / relative_path
        if candidate_path.is_symlink():
            raise ValueError(f"Fixture must not be a symbolic link: {relative_path}")
        fixture_path = candidate_path.resolve()
        try:
            fixture_path.relative_to(manifest_root)
        except ValueError as exc:
            raise ValueError(f"Fixture path escapes manifest directory: {relative_path}") from exc
        if fixture_path.is_symlink() or not fixture_path.is_file():
            raise ValueError(f"Fixture is missing or unsafe: {relative_path}")

        expected_schema_valid = fixture.get("expected_schema_valid")
        if not isinstance(expected_schema_valid, bool):
            raise ValueError(f"Fixture {fixture_id} must set expected_schema_valid.")
        expected_rules = tuple(sorted(
            str(value) for value in fixture.get("expected_relationship_rule_ids", [])
        ))
        schema_errors = validate_v4_message(fixture_path, schema)
        schema_valid = not schema_errors
        # A schema diagnostic is expected evidence for a negative fixture,
        # not a regression-suite failure when schema_valid is expected False.
        errors = list(schema_errors) if expected_schema_valid and not schema_valid else []
        actual_rules: tuple[str, ...] = ()

        if schema_valid:
            try:
                message = parse_v4_message(
                    fixture_path,
                    implementation_guide_version=selected_implementation_guide_version,
                )
                relationship_result = analyze_v4_relationships([message])
                actual_rules = tuple(sorted({
                    finding.rule_id for finding in relationship_result.findings
                }))
            except (ValueError, OSError) as exc:
                errors.append(f"Message parsing/relationship analysis failed: {exc}")

        if schema_valid != expected_schema_valid:
            errors.append(
                f"Expected schema_valid={expected_schema_valid}, received {schema_valid}."
            )
        if actual_rules != expected_rules:
            errors.append(
                "Expected relationship findings "
                f"{list(expected_rules)}, received {list(actual_rules)}."
            )
        results.append(V4RegressionCaseResult(
            fixture_id=fixture_id,
            passed=not errors,
            schema_valid=schema_valid,
            expected_schema_valid=expected_schema_valid,
            actual_relationship_rule_ids=actual_rules,
            expected_relationship_rule_ids=expected_rules,
            errors=tuple(errors),
            schema_diagnostics=tuple(schema_errors),
        ))

    history_results: list[V4HistoryRegressionCaseResult] = []
    histories = manifest.get("histories", [])
    if not isinstance(histories, list):
        raise ValueError("Regression manifest histories must be a list.")
    for history in histories:
        if not isinstance(history, dict):
            raise ValueError("Each history regression entry must be a mapping.")
        history_id = str(history.get("id", "")).strip()
        message_paths = history.get("messages")
        if not history_id or not isinstance(message_paths, list) or not message_paths:
            raise ValueError("Each history regression requires an id and non-empty messages list.")
        expected_history_rules = tuple(sorted(
            str(value) for value in history.get("expected_history_rule_ids", [])
        ))
        parsed_messages = []
        history_errors: list[str] = []
        history_schema_diagnostics: list[str] = []
        for relative_path in message_paths:
            relative = str(relative_path).strip()
            if not relative:
                history_errors.append("History message path must not be empty.")
                continue
            candidate_path = manifest_root / relative
            if candidate_path.is_symlink():
                history_errors.append(f"History fixture must not be a symbolic link: {relative}")
                continue
            fixture_path = candidate_path.resolve()
            try:
                fixture_path.relative_to(manifest_root)
            except ValueError:
                history_errors.append(f"History fixture path escapes manifest directory: {relative}")
                continue
            if fixture_path.is_symlink() or not fixture_path.is_file():
                history_errors.append(f"History fixture is missing or unsafe: {relative}")
                continue
            schema_errors = validate_v4_message(fixture_path, schema)
            if schema_errors:
                history_schema_diagnostics.extend(
                    f"{relative}: {detail}" for detail in schema_errors
                )
                history_errors.append(f"History fixture failed selected ICH schema validation: {relative}")
                continue
            try:
                parsed_messages.append(parse_v4_message(
                    fixture_path,
                    implementation_guide_version=selected_implementation_guide_version,
                ))
            except (ValueError, OSError) as exc:
                history_errors.append(f"Could not parse history fixture {relative}: {exc}")

        actual_history_rules: tuple[str, ...] = ()
        if not history_errors:
            actual_history_rules = tuple(sorted({
                finding.rule_id for finding in validate_v4_history_rules(parsed_messages)
            }))
        if actual_history_rules != expected_history_rules:
            history_errors.append(
                "Expected history findings "
                f"{list(expected_history_rules)}, received {list(actual_history_rules)}."
            )
        history_results.append(V4HistoryRegressionCaseResult(
            history_id=history_id,
            passed=not history_errors,
            actual_rule_ids=actual_history_rules,
            expected_rule_ids=expected_history_rules,
            errors=tuple(history_errors),
            schema_diagnostics=tuple(history_schema_diagnostics),
        ))

    return V4RegressionSuiteResult(
        implementation_guide_version=expected_version,
        schema_package_sha256=package.package_sha256,
        cases=tuple(results),
        history_cases=tuple(history_results),
    )
