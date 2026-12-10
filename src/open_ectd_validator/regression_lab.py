"""Deterministic, declarative regression laboratory for proposed rules.

The laboratory executes a small allow-listed predicate language against local
historical submission fixtures. It never imports or evaluates user code.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
from typing import Any
from uuid import uuid4

import yaml
from lxml import etree

LAB_SCHEMA_VERSION = 1
_ALLOWED_OPERATORS = {"path_exists", "path_missing", "file_count_gt", "file_count_eq", "xml_xpath_exists", "xml_xpath_count_eq", "xml_xpath_text_equals", "pdf_text_contains", "pdf_page_count_gt", "lifecycle_operation_count_eq"}
_ALLOWED_SEVERITIES = {"ERROR", "WARNING", "INFO"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_relative(value: str) -> PurePosixPath:
    path = PurePosixPath(str(value).replace("\\", "/"))
    if not value or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Fixture paths must be safe relative paths: {value!r}.")
    if re.match(r"^[A-Za-z]:", str(value)):
        raise ValueError("Drive-qualified paths are not allowed.")
    return path


def validate_executable_rule(rule: dict[str, Any]) -> list[str]:
    errors = []
    if not isinstance(rule, dict):
        return ["Executable rule must be a mapping."]
    predicate = rule.get("predicate")
    if not isinstance(predicate, dict):
        return ["Executable rule requires a predicate mapping."]
    operator = predicate.get("operator")
    if operator not in _ALLOWED_OPERATORS:
        errors.append(f"Unsupported predicate operator: {operator!r}.")
    try:
        _safe_relative(str(predicate.get("path", "")))
    except ValueError as exc:
        errors.append(str(exc))
    if operator in {"file_count_gt", "file_count_eq", "xml_xpath_count_eq", "pdf_page_count_gt", "lifecycle_operation_count_eq"}:
        if not isinstance(predicate.get("value"), int) or predicate["value"] < 0:
            errors.append("Count predicates require a non-negative integer value.")
    if operator.startswith("xml_xpath_") and (
        not isinstance(predicate.get("expression"), str) or not predicate["expression"].strip()
    ):
        errors.append("XML XPath predicates require a non-empty expression.")
    if operator == "xml_xpath_text_equals" and not isinstance(predicate.get("expected"), str):
        errors.append("xml_xpath_text_equals requires an expected text value.")
    if operator == "pdf_text_contains" and not isinstance(predicate.get("text"), str):
        errors.append("pdf_text_contains requires a text value.")
    if operator == "lifecycle_operation_count_eq" and predicate.get("operation") not in {"new", "replace", "append", "delete"}:
        errors.append("Lifecycle operation must be new, replace, append or delete.")
    if "namespaces" in predicate and (
        not isinstance(predicate["namespaces"], dict)
        or any(not isinstance(k, str) or not isinstance(v, str) for k, v in predicate["namespaces"].items())
    ):
        errors.append("XPath namespaces must be a string-to-string mapping.")
    if rule.get("severity", "ERROR") not in _ALLOWED_SEVERITIES:
        errors.append("Executable rule severity must be ERROR, WARNING or INFO.")
    if not isinstance(rule.get("message", "Proposed rule finding"), str):
        errors.append("Finding message must be text.")
    return errors


def _resolve_fixture(root: Path, relative: str) -> Path:
    rel = _safe_relative(relative)
    base = root.resolve()
    target = base.joinpath(*rel.parts).resolve()
    if target != base and base not in target.parents:
        raise ValueError("Fixture path escapes its fixture root.")
    if not target.is_dir():
        raise ValueError(f"Historical fixture directory does not exist: {relative}.")
    return target


def _evaluate_predicate(submission: Path, predicate: dict[str, Any]) -> bool:
    rel = _safe_relative(str(predicate["path"]))
    target = submission.joinpath(*rel.parts)
    operator = predicate["operator"]
    if operator == "path_exists":
        return target.exists()
    if operator == "path_missing":
        return not target.exists()
    if operator in {"file_count_gt", "file_count_eq"}:
        if target.is_dir():
            count = sum(1 for item in target.rglob("*") if item.is_file())
        elif target.is_file():
            count = 1
        else:
            count = 0
        return count > predicate["value"] if operator == "file_count_gt" else count == predicate["value"]

    from .content_analysis import evaluate_xpath, inspect_pdf, interpret_lifecycle_operations
    if operator.startswith("xml_xpath_"):
        if any(char in str(rel) for char in "*?["):
            candidates = sorted(
                item for item in submission.glob(str(rel))
                if item.is_file() and not item.is_symlink()
            )
        else:
            candidates = [submission.joinpath(*rel.parts)]
        results = []
        for candidate in candidates:
            resolved = candidate.resolve()
            try:
                relative_candidate = resolved.relative_to(submission.resolve()).as_posix()
            except ValueError as exc:
                raise ValueError("XPath candidate escapes its fixture root.") from exc
            if resolved.is_file():
                results.append(evaluate_xpath(
                    submission, relative_candidate, predicate["expression"],
                    predicate.get("namespaces"),
                ))
        if operator == "xml_xpath_exists":
            return any(bool(value) and bool(value[0]) for value in results)
        if operator == "xml_xpath_count_eq":
            return sum(len(value) for value in results) == predicate["value"]
        if operator == "xml_xpath_text_equals":
            return any(bool(value) and str(value[0]).strip() == predicate["expected"]
                       for value in results)
    if operator in {"pdf_text_contains", "pdf_page_count_gt"}:
        analysis = inspect_pdf(submission, str(rel), include_page_text=True)
        if operator == "pdf_page_count_gt":
            return analysis["page_count"] > predicate["value"]
        text_value = "\\n".join(page["text"] or "" for page in analysis["pages"])
        if not predicate.get("case_sensitive", False):
            return predicate["text"].casefold() in text_value.casefold()
        return predicate["text"] in text_value
    if operator == "lifecycle_operation_count_eq":
        lifecycle_path = target.resolve()
        try:
            lifecycle_path.relative_to(submission.resolve())
        except ValueError as exc:
            raise ValueError("Lifecycle XML path escapes its fixture root.") from exc
        if not lifecycle_path.is_file():
            raise FileNotFoundError(str(rel))
        lifecycle = interpret_lifecycle_operations(lifecycle_path, ectd_version=predicate.get("ectd_version", "3.2.2"))
        return lifecycle["operation_counts"].get(predicate["operation"], 0) == predicate["value"]
    raise ValueError(f"Unsupported predicate operator: {operator}.")


def evaluate_executable_rule(rule: dict[str, Any], submission_root: str | Path) -> dict[str, Any]:
    errors = validate_executable_rule(rule)
    if errors:
        raise ValueError("; ".join(errors))
    root = Path(submission_root).resolve()
    triggered = _evaluate_predicate(root, rule["predicate"])
    return {
        "triggered": triggered,
        "finding": ({
            "rule_id": rule.get("rule_id", "PROPOSED-RULE"),
            "severity": rule.get("severity", "ERROR"),
            "message": rule.get("message", "Proposed rule finding"),
            "path": rule["predicate"]["path"],
        } if triggered else None),
    }


def empty_laboratory() -> dict[str, Any]:
    return {"schema_version": LAB_SCHEMA_VERSION, "runs": [], "releases": []}


def load_laboratory(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.exists():
        return empty_laboratory()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load regression laboratory: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != LAB_SCHEMA_VERSION:
        raise ValueError("Unsupported regression laboratory schema.")
    if not isinstance(data.get("runs"), list) or not isinstance(data.get("releases"), list):
        raise ValueError("Regression laboratory runs and releases must be lists.")
    return data


def save_laboratory(data: dict[str, Any], path: str | Path) -> Path:
    if data.get("schema_version") != LAB_SCHEMA_VERSION:
        raise ValueError("Unsupported regression laboratory schema.")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, target)
    return target


def generate_fixture_manifest(regression_spec: dict[str, Any], fixture_paths: dict[str, str],
                              baseline_findings: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """Turn an approved regression specification into an executable fixture manifest."""
    cases = regression_spec.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Regression specification must contain cases.")
    output = []
    seen = set()
    for case in cases:
        case_id = case.get("case_id")
        if not case_id or case_id in seen:
            raise ValueError("Regression case IDs must be present and unique.")
        seen.add(case_id)
        if case_id not in fixture_paths:
            raise ValueError(f"Fixture directory is required for case {case_id}.")
        expected = case.get("expected")
        if expected not in {"Pass", "Fail", "Not applicable"}:
            raise ValueError(f"Unsupported expected outcome for {case_id}.")
        output.append({
            "case_id": case_id, "fixture_path": fixture_paths[case_id],
            "expected": expected,
            "baseline_findings": list((baseline_findings or {}).get(case_id, [])),
            "purpose": case.get("purpose", ""),
        })
    return {"manifest_schema_version": 1, "rule_id": regression_spec.get("rule_id"),
            "cases": output}


def _file_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(rel + b"\\0")
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def run_regression_suite(*, manifest: dict[str, Any], fixture_root: str | Path,
                         proposed_rule: dict[str, Any], old_rule: dict[str, Any] | None = None,
                         draft_record: dict[str, Any] | None = None,
                         run_id: str | None = None, executed_at: str | None = None) -> dict[str, Any]:
    """Run baseline and proposed declarative rules against local fixture folders.

    baseline_findings are imported historical observations for the candidate
    rule ID. If old_rule is supplied, it is evaluated independently as well.
    """
    errors = validate_executable_rule(proposed_rule)
    if errors:
        raise ValueError("Invalid proposed rule: " + "; ".join(errors))
    if manifest.get("rule_id") and proposed_rule.get("rule_id") != manifest.get("rule_id"):
        raise ValueError("Proposed rule ID does not match the regression specification.")
    if draft_record is not None and (
        draft_record.get("executable_rule") != proposed_rule
        or draft_record.get("rule_id") != proposed_rule.get("rule_id")
    ):
        raise ValueError("Proposed executable rule does not match the saved rule draft.")
    if old_rule is not None:
        errors = validate_executable_rule(old_rule)
        if errors:
            raise ValueError("Invalid baseline rule: " + "; ".join(errors))
    root = Path(fixture_root).resolve()
    cases = manifest.get("cases")
    if manifest.get("manifest_schema_version") != 1 or not isinstance(cases, list) or not cases:
        raise ValueError("A version 1 fixture manifest with at least one case is required.")
    results = []
    for case in cases:
        fixture = _resolve_fixture(root, case["fixture_path"])
        expected = case.get("expected")
        if expected not in {"Pass", "Fail", "Not applicable"}:
            raise ValueError(f"Invalid expected outcome for {case.get('case_id')}.")
        proposed = evaluate_executable_rule(proposed_rule, fixture)["triggered"]
        old_triggered = (_evaluate_predicate(fixture, old_rule["predicate"])
                         if old_rule else proposed_rule.get("rule_id") in case.get("baseline_findings", []))
        if expected == "Not applicable":
            classification = "NOT_APPLICABLE"
            correct = not proposed
        else:
            expected_triggered = expected == "Fail"
            if proposed and expected_triggered:
                classification = "TRUE_POSITIVE"
            elif proposed and not expected_triggered:
                classification = "FALSE_POSITIVE"
            elif not proposed and expected_triggered:
                classification = "FALSE_NEGATIVE"
            else:
                classification = "TRUE_NEGATIVE"
            correct = proposed == expected_triggered
        results.append({
            "case_id": case["case_id"], "fixture_path": case["fixture_path"],
            "fixture_sha256": _file_fingerprint(fixture),
            "expected": expected, "old_triggered": bool(old_triggered),
            "proposed_triggered": proposed, "classification": classification,
            "correct": correct, "changed_from_old": bool(old_triggered) != proposed,
            "purpose": case.get("purpose", ""),
        })
    counts = {key: sum(1 for item in results if item["classification"] == key)
              for key in ("TRUE_POSITIVE", "FALSE_POSITIVE", "TRUE_NEGATIVE",
                          "FALSE_NEGATIVE", "NOT_APPLICABLE")}
    failures = [item for item in results if not item["correct"]]
    return {
        "report_schema_version": 1,
        "run_id": run_id or f"REG-{uuid4().hex[:12].upper()}",
        "executed_at": executed_at or _now(),
        "rule_id": proposed_rule.get("rule_id", manifest.get("rule_id")),
        "manifest_rule_id": manifest.get("rule_id"),
        "proposed_rule": deepcopy(proposed_rule),
        "draft_id": (draft_record or {}).get("draft_id"),
        "draft_author": (draft_record or {}).get("author"),
        "draft_version": (draft_record or {}).get("version"),
        "draft_status": (draft_record or {}).get("draft_status"),
        "draft_approval": deepcopy((draft_record or {}).get("approval")),
        "profile_path": (draft_record or {}).get("profile_path"),
        "profile_id": (draft_record or {}).get("profile_id"),
        "profile_rule_patch": ({key: deepcopy(draft_record[key]) for key in
            ("title", "status", "regulatory_criterion", "description", "source_ids")
            if key in draft_record} if draft_record else None),
        "proposed_sources": deepcopy((draft_record or {}).get("proposed_sources", {})),
        "baseline_mode": "declarative_rule" if old_rule else "historical_observations",
        "fixture_count": len(results), "counts": counts,
        "false_positive_count": counts["FALSE_POSITIVE"],
        "false_negative_count": counts["FALSE_NEGATIVE"],
        "unexpected_finding_count": len(failures),
        "changed_outcome_count": sum(1 for item in results if item["changed_from_old"]),
        "release_candidate": bool(results) and not failures,
        "results": results,
        "limitations": [
            "Fixture labels are reviewer-supplied expected outcomes, not regulatory ground truth.",
            "Imported historical findings are observations from prior runs, not proof of rule correctness.",
            "The declarative predicate language is intentionally limited and does not execute arbitrary code.",
            "A passing regression suite does not establish regulatory applicability or authority acceptance.",
        ],
    }


def store_regression_run(laboratory: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    if laboratory.get("schema_version") != LAB_SCHEMA_VERSION:
        raise ValueError("Unsupported regression laboratory schema.")
    laboratory.setdefault("runs", []).append(deepcopy(report))
    return report


def render_regression_html(report: dict[str, Any]) -> str:
    esc = lambda value: (str(value).replace("&", "&amp;").replace("<", "&lt;")
                         .replace(">", "&gt;").replace('"', "&quot;"))
    rows = "".join(
        "<tr>" + "".join(f"<td>{esc(item[key])}</td>" for key in
        ("case_id", "fixture_path", "expected", "old_triggered",
         "proposed_triggered", "classification", "fixture_sha256")) + "</tr>"
        for item in report["results"]
    )
    return ("<!doctype html><html><head><meta charset='utf-8'><title>Rule regression evidence</title>"
            "<style>body{font:14px system-ui;margin:2rem;color:#20242a}table{border-collapse:collapse;width:100%}"
            "th,td{border:1px solid #bbb;padding:.45rem;text-align:left;overflow-wrap:anywhere}"
            "th{background:#eee}code{overflow-wrap:anywhere}</style></head><body>"
            f"<h1>Automated Rule Regression Evidence</h1><p>Run: {esc(report['run_id'])}</p>"
            f"<p>Rule: {esc(report['rule_id'])} | Fixtures: {report['fixture_count']}</p>"
            f"<p>TP: {report['counts']['TRUE_POSITIVE']} | FP: {report['false_positive_count']} | "
            f"TN: {report['counts']['TRUE_NEGATIVE']} | FN: {report['false_negative_count']} | "
            f"Not applicable: {report['counts']['NOT_APPLICABLE']}</p>"
            f"<p>Changed outcomes: {report['changed_outcome_count']} | "
            f"Unexpected findings: {report['unexpected_finding_count']}</p>"
            "<table><thead><tr><th>Case</th><th>Fixture</th><th>Expected</th><th>Old</th>"
            "<th>Proposed</th><th>Classification</th><th>Fixture SHA-256</th></tr></thead>"
            f"<tbody>{rows}</tbody></table><h2>Limitations</h2><ul>"
            + "".join(f"<li>{esc(item)}</li>" for item in report["limitations"])
            + "</ul></body></html>")


def approve_release(laboratory: dict[str, Any], run_id: str, *, reviewer: str,
                    note: str, approved_at: str | None = None) -> dict[str, Any]:
    report = next((item for item in laboratory.get("runs", [])
                   if item.get("run_id") == run_id), None)
    if report is None:
        raise KeyError(f"Unknown regression run: {run_id}.")
    if not report.get("release_candidate") or report.get("unexpected_finding_count") != 0:
        raise ValueError("Release approval requires a clean regression report with no false positives or false negatives.")
    approval = report.get("draft_approval") or {}
    if report.get("draft_status") != "Approved" or approval.get("decision") != "Approved":
        raise ValueError("The linked rule draft must already have independent Rule Studio approval.")
    if approval.get("draft_version") != report.get("draft_version"):
        raise ValueError("Rule Studio approval does not match the tested draft version.")
    if not reviewer.strip() or not note.strip():
        raise ValueError("Independent reviewer and approval note are required.")
    if report.get("draft_author") and reviewer.strip().casefold() == report["draft_author"].strip().casefold():
        raise ValueError("The rule author cannot approve the release.")
    release = {
        "release_id": f"REL-{uuid4().hex[:12].upper()}",
        "run_id": run_id, "rule_id": report["rule_id"],
        "reviewer": reviewer.strip(), "note": note.strip(),
        "approved_at": approved_at or _now(), "profile_updated": False,
    }
    laboratory.setdefault("releases", []).append(release)
    return release


def apply_approved_profile_patch(laboratory: dict[str, Any], release_id: str,
                                 profile_path: str | Path) -> dict[str, Any]:
    """Apply a reviewed declarative rule to a YAML profile after release approval.

    Creates a timestamped backup and validates the resulting profile before
    atomically replacing it. This is an explicit local release action.
    """
    release = next((item for item in laboratory.get("releases", [])
                    if item.get("release_id") == release_id), None)
    if release is None:
        raise ValueError("A recorded release approval is required.")
    if release.get("profile_updated"):
        raise ValueError("This release has already been applied.")
    report = next(item for item in laboratory["runs"] if item["run_id"] == release["run_id"])
    if not report.get("release_candidate"):
        raise ValueError("The linked regression report is not release-ready.")
    rule = report["proposed_rule"]
    target = Path(profile_path)
    if report.get("profile_path") and target.name != Path(report["profile_path"]).name:
        raise ValueError("Release target does not match the profile selected in the approved rule draft.")
    errors = validate_executable_rule(rule)
    if errors:
        raise ValueError("; ".join(errors))
    raw = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("rules"), list):
        raise ValueError("Target profile YAML has an invalid structure.")
    if report.get("profile_id") and raw.get("profile_id") != report["profile_id"]:
        raise ValueError("Release target profile ID does not match the approved draft.")
    rule_id = report["rule_id"]
    for source_id, source in (report.get("proposed_sources") or {}).items():
        if source_id in raw.get("sources", {}) and raw["sources"][source_id] != source:
            raise ValueError(f"Proposed source ID {source_id} conflicts with the selected profile.")
        raw.setdefault("sources", {})[source_id] = deepcopy(source)
    matches = [item for item in raw["rules"] if item.get("rule_id") == rule_id]
    if len(matches) > 1:
        raise ValueError("Target profile contains duplicate rule IDs.")
    metadata = report.get("profile_rule_patch") or {}
    required_metadata = {"title", "status", "regulatory_criterion", "description", "source_ids"}
    if not required_metadata.issubset(metadata):
        raise ValueError("Release is missing the reviewed profile rule metadata.")
    if matches:
        matches[0].update(deepcopy(metadata))
        matches[0]["executable_rule"] = deepcopy(rule)
    else:
        raw["rules"].append({
            "rule_id": rule_id, **deepcopy(metadata),
            "executable_rule": deepcopy(rule),
        })
    rendered = yaml.safe_dump(raw, sort_keys=False, allow_unicode=True)
    from .profiles import load_profile
    import tempfile
    with tempfile.TemporaryDirectory(dir=str(target.parent)) as temp_dir:
        candidate = Path(temp_dir) / target.name
        candidate.write_text(rendered, encoding="utf-8")
        load_profile(candidate)
        backup = target.with_name(target.name + f".{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}.bak")
        backup.write_bytes(target.read_bytes())
        temp_target = target.with_suffix(target.suffix + ".tmp")
        temp_target.write_text(rendered, encoding="utf-8")
        os.replace(temp_target, target)
    release["profile_updated"] = True
    release["profile_path"] = str(target)
    release["backup_path"] = str(backup)
    release["updated_at"] = _now()
    return release
