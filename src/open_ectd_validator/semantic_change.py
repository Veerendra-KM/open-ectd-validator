"""Explainable, heuristic classification of specification text changes.

Labels are candidates supported by explicit textual evidence. They are not
regulatory interpretations, legal determinations or applicability decisions.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

_RULE_ID = re.compile(
    r"\b(?:FDA|EU|EMA|HC|TGA|PMDA|ICH)[-_ ]?(?:CRIT|VAL|M1|RULE)[-_ ]?\d{1,6}\b",
    re.I,
)
_DATE = re.compile(
    r"\b(?:effective(?:\s+from|\s+date)?|implementation\s+date|mandatory\s+from)"
    r"\s*[:\-]?\s*(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
    r"\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})",
    re.I,
)
_VOCAB = re.compile(
    r"\b(controlled vocabulary|controlled terminology|code list|code-list|"
    r"enumerated value|permitted value|allowed value|valid value|"
    r"vocabulary package|value set)\b", re.I,
)
_LIFECYCLE = re.compile(
    r"\b(context of use|lifecycle(?:\s+operation)?|"
    r"operation\s*[:\-]?\s*(?:new|replace|append|delete)|"
    r"(?:new|replace|append|delete)\s+operation)\b", re.I,
)
_VALIDATION = re.compile(
    r"\b(validation criterion|validation criteria|validation rule|"
    r"technical rejection|error message|rule id|criterion|criteria)\b", re.I,
)
_NORMATIVE = re.compile(r"\b(must|shall|required|is required to|are required to)\b", re.I)
_WITHDRAWAL = re.compile(
    r"\b(withdrawn|withdrawal|rescinded|superseded|obsolete|no longer required|"
    r"deleted requirement|requirement removed)\b", re.I,
)
_GUIDANCE = re.compile(
    r"\b(guidance|clarification|clarifies|clarified|for example|example|"
    r"recommendation|recommended|illustrative|editorial)\b", re.I,
)


def _text(lines: list[str]) -> str:
    return "\n".join(str(line) for line in lines)


def _unique_evidence(pattern: re.Pattern, old_text: str, new_text: str) -> list[str]:
    evidence = []
    for label, value in (("previous", old_text), ("current", new_text)):
        for match in pattern.finditer(value):
            excerpt = match.group(0).strip()
            item = f"{label}: {excerpt}"
            if item not in evidence:
                evidence.append(item)
    return evidence


def classify_change_hunk(hunk: dict[str, Any], index: int = 0) -> dict[str, Any]:
    """Classify one diff hunk using ordered, explicit textual signals."""
    old_text = _text(hunk.get("old_text", []))
    new_text = _text(hunk.get("new_text", []))
    combined = f"{old_text}\n{new_text}"
    change_type = hunk.get("change_type", "modified")
    categories: list[tuple[str, re.Pattern, str]] = [
        ("effective_date_change", _DATE,
         "An effective/implementation-date phrase occurs in the changed passage."),
        ("controlled_vocabulary_change", _VOCAB,
         "A controlled-vocabulary or code-list term occurs in the changed passage."),
        ("lifecycle_rule_change", _LIFECYCLE,
         "An eCTD lifecycle or Context of Use term occurs in the changed passage."),
        ("modified_validation_criterion", _VALIDATION,
         "Validation-criterion terminology occurs in the changed passage."),
    ]
    matches = []
    for category, pattern, explanation in categories:
        evidence = _unique_evidence(pattern, old_text, new_text)
        if evidence:
            matches.append({
                "category": category,
                "explanation": explanation,
                "evidence": evidence,
            })

    if not matches and change_type == "added" and _NORMATIVE.search(new_text):
        matches.append({
            "category": "new_requirement_candidate",
            "explanation": "New text contains normative language such as must, shall or required.",
            "evidence": _unique_evidence(_NORMATIVE, old_text, new_text),
        })
    elif not matches and change_type == "removed" and _NORMATIVE.search(old_text):
        explicit = _WITHDRAWAL.search(new_text) or _WITHDRAWAL.search(combined)
        matches.append({
            "category": "withdrawn_requirement_candidate" if explicit else "removed_requirement_text",
            "explanation": (
                "Removed normative text is accompanied by explicit withdrawal wording."
                if explicit else
                "Normative requirement wording was removed; withdrawal is not established."
            ),
            "evidence": _unique_evidence(_NORMATIVE, old_text, new_text)
            + _unique_evidence(_WITHDRAWAL, old_text, new_text),
        })

    if not matches and _GUIDANCE.search(combined):
        matches.append({
            "category": "guidance_or_clarification_change",
            "explanation": "Guidance, clarification or illustrative wording occurs in the changed passage.",
            "evidence": _unique_evidence(_GUIDANCE, old_text, new_text),
        })
    if not matches:
        matches.append({
            "category": "unclassified_text_change",
            "explanation": "No configured regulatory change signal matched this passage.",
            "evidence": [],
        })

    rule_ids = sorted(set(_RULE_ID.findall(combined)), key=str.casefold)
    return {
        "hunk_index": index,
        "text_change_type": change_type,
        "classifications": matches,
        "candidate_rule_ids": rule_ids,
        "review_required": True,
        "classification_method": "Ordered deterministic keyword/pattern rules",
        "regulatory_interpretation_confirmed": False,
    }


def classify_change_hunks(hunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify a diff and summarize candidate categories without asserting impact."""
    results = [classify_change_hunk(hunk, index) for index, hunk in enumerate(hunks)]
    counts = Counter(
        item["category"]
        for result in results
        for item in result["classifications"]
    )
    return {
        "method": "Deterministic, explainable text-pattern classification",
        "classifications": results,
        "category_counts": dict(sorted(counts.items())),
        "review_status": "Pending human regulatory review",
        "regulatory_impact_confirmed": False,
        "limitations": [
            "Keyword patterns do not understand legal or regulatory meaning.",
            "A removed requirement passage is not proof that a regulator withdrew the requirement.",
            "A detected date is not proof of an effective-date change unless confirmed against the official source.",
            "Classification can miss paraphrases, table-layout changes, scanned content and context spanning multiple sections.",
            "A human reviewer must confirm the category, governing source, authority, applicability and required action.",
        ],
    }
