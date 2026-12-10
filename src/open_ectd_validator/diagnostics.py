"""Deterministic classification and duplicate analysis for validation findings."""
import hashlib
import json
import re
from collections import defaultdict
from pathlib import PurePosixPath
from typing import Iterable
from .models import Finding
from .regulatory_vocabulary import enrich_finding_record

_RULE_CATEGORIES = {
    "XML-WF": "XML syntax", "XSD": "Schema validation", "DTD": "Schema validation",
    "REF": "File references", "SEQ": "Sequence structure", "MD5": "Checksum integrity",
    "LIFE": "Lifecycle and identifiers", "FDA-CRIT": "Regional metadata",
    "EU-M1": "Regional metadata", "EU-VAL": "Regional validation",
    "EU-FMT": "File format and placement", "PKG": "Package structure",
}
_SEVERITY_RANK = {"ERROR": 0, "WARNING": 1, "INFO": 2}


def classify_finding(finding: Finding) -> str:
    """Use an explicit category, or infer a broad category from the rule family."""
    if finding.category and finding.category.strip():
        return finding.category.strip()
    for prefix, category in _RULE_CATEGORIES.items():
        if finding.rule_id == prefix or finding.rule_id.startswith(prefix + "-"):
            return category
    return "General inspection"


def _normalized_path(value: str | None) -> str:
    if not value:
        return ""
    return str(PurePosixPath(value.replace("\\", "/")))


def _signature(finding: Finding) -> str:
    """Fingerprint equivalent diagnostics without discarding occurrences."""
    payload = {
        "rule_id": finding.rule_id,
        "path": _normalized_path(finding.path),
        "line": finding.line,
        "column": finding.column,
        "message": re.sub(r"\s+", " ", finding.message).strip(),
        "technical_detail": (finding.technical_detail or "").strip(),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def analyze_findings(findings: Iterable[Finding]) -> dict:
    """Classify findings and group exact duplicates; retain every occurrence."""
    items = list(findings)
    groups: dict[str, list[dict]] = defaultdict(list)
    enriched = []
    for finding in items:
        signature = _signature(finding)
        record = finding.to_dict()
        record["category"] = classify_finding(finding)
        record["finding_id"] = signature
        record = enrich_finding_record(record)
        groups[signature].append(record)
        enriched.append(record)

    duplicate_groups = []
    for signature, occurrences in sorted(groups.items()):
        if len(occurrences) < 2:
            continue
        duplicate_groups.append({
            "finding_id": signature,
            "rule_id": occurrences[0]["rule_id"],
            "category": occurrences[0]["category"],
            "regulatory_context": occurrences[0].get("regulatory_context", {}),
            "severity": min(
                (item["severity"] for item in occurrences),
                key=lambda value: _SEVERITY_RANK.get(value, 9),
            ),
            "occurrence_count": len(occurrences),
            "paths": sorted({item["path"] for item in occurrences if item["path"]}),
            "message": occurrences[0]["message"],
        })

    category_counts: dict[str, int] = defaultdict(int)
    domain_counts: dict[str, int] = defaultdict(int)
    authority_counts: dict[str, int] = defaultdict(int)
    failure_mode_counts: dict[str, int] = defaultdict(int)
    remediation_counts: dict[str, int] = defaultdict(int)
    for item in enriched:
        category_counts[item["category"]] += 1
        context = item.get("regulatory_context", {})
        domain_counts[context.get("domain", "Unclassified")] += 1
        if context.get("authority"):
            authority_counts[context["authority"]] += 1
        failure_mode_counts[context.get("failure_mode", "Unknown")] += 1
        remediation_counts[context.get("remediation_class", "Unknown")] += 1
    return {
        "findings": enriched,
        "regulatory_summary": {
            "by_domain": [
                {"domain": key, "count": value}
                for key, value in sorted(domain_counts.items())
            ],
            "by_authority": [
                {"authority": key, "count": value}
                for key, value in sorted(authority_counts.items())
            ],
            "by_failure_mode": [
                {"failure_mode": key, "count": value}
                for key, value in sorted(failure_mode_counts.items())
            ],
            "by_remediation_class": [
                {"remediation_class": key, "count": value}
                for key, value in sorted(remediation_counts.items())
            ],
        },
        "category_summary": [
            {"category": category, "count": count}
            for category, count in sorted(category_counts.items())
        ],
        "duplicate_groups": duplicate_groups,
        "duplicate_occurrences": sum(
            group["occurrence_count"] - 1 for group in duplicate_groups
        ),
    }
