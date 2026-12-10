import pytest

from open_ectd_validator.semantic_change import (
    classify_change_hunk,
    classify_change_hunks,
)


@pytest.mark.parametrize(
    ("old_text", "new_text", "change_type", "expected"),
    [
        (
            ["Effective date: 2025-01-01"],
            ["Effective date: 2026-04-01"],
            "modified",
            "effective_date_change",
        ),
        (
            ["Controlled vocabulary version 6"],
            ["Controlled vocabulary version 7"],
            "modified",
            "controlled_vocabulary_change",
        ),
        (
            ["The Replace operation applies to the document."],
            ["The Append operation applies to the document."],
            "modified",
            "lifecycle_rule_change",
        ),
        (
            ["Validation criterion FDA-CRIT-0002 is High."],
            ["Validation criterion FDA-CRIT-0002 is Critical."],
            "modified",
            "modified_validation_criterion",
        ),
        (
            [],
            ["Applicants must provide the additional document."],
            "added",
            "new_requirement_candidate",
        ),
        (
            ["Applicants shall provide the additional document."],
            ["This requirement is withdrawn."],
            "removed",
            "withdrawn_requirement_candidate",
        ),
        (
            ["Applicants shall provide the additional document."],
            [],
            "removed",
            "removed_requirement_text",
        ),
        (
            ["The paragraph was revised for readability."],
            ["The paragraph was edited for readability."],
            "modified",
            "unclassified_text_change",
        ),
    ],
)
def test_semantic_change_categories_are_evidence_based(
    old_text, new_text, change_type, expected
):
    result = classify_change_hunk(
        {"old_text": old_text, "new_text": new_text, "change_type": change_type}
    )
    categories = [item["category"] for item in result["classifications"]]
    assert expected in categories
    assert result["review_required"] is True
    assert result["regulatory_interpretation_confirmed"] is False


def test_classifier_reports_rule_ids_and_evidence():
    report = classify_change_hunks([
        {
            "change_type": "modified",
            "old_text": ["Validation criterion FDA-CRIT-0002 is High."],
            "new_text": ["Validation criterion FDA-CRIT-0002 is Critical."],
        }
    ])
    item = report["classifications"][0]
    assert item["candidate_rule_ids"] == ["FDA-CRIT-0002"]
    assert item["classifications"][0]["evidence"]
    assert report["category_counts"]["modified_validation_criterion"] == 1
    assert report["regulatory_impact_confirmed"] is False
    assert report["review_status"] == "Pending human regulatory review"


def test_plain_word_new_does_not_trigger_lifecycle_classification():
    result = classify_change_hunk({
        "change_type": "added",
        "old_text": [],
        "new_text": ["A new submission document must be provided."],
    })
    categories = [item["category"] for item in result["classifications"]]
    assert "lifecycle_rule_change" not in categories
