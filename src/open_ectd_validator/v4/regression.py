"""Version-pinned regression runner for eCTD v4.0 XML fixtures."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .lifecycle import analyze_v4_relationships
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
class V4RegressionSuiteResult:
    implementation_guide_version: str
    schema_package_sha256: str
    cases: tuple[V4RegressionCaseResult, ...]

    @property
    def passed(self) -> bool:
        return bool(self.cases) and all(case.passed for case in self.cases)

    @property
    def passed_count(self) -> int:
        return sum(case.passed for case in self.cases)

    @property
    def failed_count(self) -> int:
        return sum(not case.passed for case in self.cases)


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

    return V4RegressionSuiteResult(
        implementation_guide_version=expected_version,
        schema_package_sha256=package.package_sha256,
        cases=tuple(results),
    )
