from pathlib import Path

import pytest

from open_ectd_validator.change_impact import (
    CHANGE_STATUSES, add_change_event, assess_and_store_change,
    assess_change_impact, create_change_event, empty_change_register,
    load_change_register, save_change_register, update_change_status,
)
from open_ectd_validator.knowledge_base import load_knowledge_base


def _event(**overrides):
    values = {
        "authority": "FDA",
        "source_id": "FDA_CRITERIA_47",
        "title": "FDA validation criteria revision",
        "change_type": "Validation criteria update",
        "summary": "A new validation criteria revision was published.",
        "source_url": "https://www.fda.gov/media/87056/download",
        "published_date": "2026-10-01",
        "effective_date": "2026-10-16",
        "previous_version": "4.6",
        "new_version": "4.7",
        "affected_versions": ["eCTD 3.2.2", "US M1 3.3"],
        "event_id": "REG-FDA-001",
        "recorded_at": "2026-12-10T00:00:00+00:00",
    }
    values.update(overrides)
    return create_change_event(**values)


def test_change_event_validates_required_fields_dates_and_source_url():
    with pytest.raises(ValueError, match="Published date"):
        _event(published_date="16/10/2026")
    with pytest.raises(ValueError, match="HTTP"):
        _event(source_url="file:///local.pdf")
    with pytest.raises(ValueError, match="Required"):
        _event(title=" ")


def test_change_register_round_trip_and_duplicate_protection(tmp_path: Path):
    path = tmp_path / "changes" / "register.json"
    register = empty_change_register()
    event = _event()
    add_change_event(register, event)
    save_change_register(register, path)
    loaded = load_change_register(path)
    assert loaded["events"][0]["event_id"] == "REG-FDA-001"
    with pytest.raises(ValueError, match="already exists"):
        add_change_event(loaded, event)


def test_status_history_preserves_previous_and_new_values():
    register = empty_change_register()
    add_change_event(register, _event())
    event = update_change_status(
        register, "REG-FDA-001", "Action Required",
        reviewer="Regulatory Intelligence", note="Assess implementation impact.",
        updated_at="2026-12-10T01:00:00+00:00",
    )
    assert event["status"] == "Action Required"
    assert event["review_notes"][0]["previous_status"] == "New"
    assert event["review_notes"][0]["new_status"] == "Action Required"
    assert CHANGE_STATUSES == {
        "New", "Under Review", "Impact Assessed", "Action Required",
        "Implemented", "Closed", "Not Applicable",
    }


def test_fda_source_assessment_links_criteria_and_profile_rules():
    kb = load_knowledge_base()
    profiles = Path(__file__).resolve().parents[1] / "profiles"
    impact = assess_change_impact(_event(), kb, profiles)
    assert any(item.get("rule_id") == "FDA-CRIT-0002"
               for item in impact["candidate_rule_impacts"])
    assert any(item.get("rule_id") == "FDA-CRIT-1306"
               for item in impact["candidate_rule_impacts"])
    assert {item["id"] for item in impact["affected_criteria"]} == {
        "FDA-CRIT-0002", "FDA-CRIT-0003", "FDA-CRIT-0004",
        "FDA-CRIT-0005", "FDA-CRIT-0006", "FDA-CRIT-0007",
        "FDA-CRIT-1034", "FDA-CRIT-1051", "FDA-CRIT-1068",
        "FDA-CRIT-1085", "FDA-CRIT-1102", "FDA-CRIT-1136",
        "FDA-CRIT-1170", "FDA-CRIT-1289", "FDA-CRIT-1306",
    }
    assert "FDA-ECTD-3.2.2" in impact["affected_profiles"]
    assert impact["human_review_required"] is True
    assert any("does not fetch" in item for item in impact["limitations"])


def test_assess_and_store_updates_event_status_and_retains_assessment():
    register = empty_change_register()
    add_change_event(register, _event())
    result = assess_and_store_change(
        register, "REG-FDA-001",
        profile_directory=Path(__file__).resolve().parents[1] / "profiles",
    )
    event = register["events"][0]
    assert result["source_id"] == "FDA_CRITERIA_47"
    assert event["status"] == "Impact Assessed"
    assert event["impact_assessment"]["candidate_rule_impacts"]


def test_unknown_source_is_not_guessed():
    with pytest.raises(ValueError, match="Unknown knowledge-base source"):
        assess_change_impact(_event(source_id="UNLISTED_SOURCE"))



def test_portfolio_impact_shortlists_authority_applications_and_historical_snapshots():
    from open_ectd_validator.change_impact import assess_portfolio_impact

    event = _event()
    candidates = [
        {"rule_id": "FDA-CRIT-1306"},
        {"rule_id": "FDA-CRIT-0002"},
    ]
    projects = [
        {
            "metadata": {
                "project": "Project FDA", "product": "Drug A",
                "application": "NDA 123", "authority": "US FDA CDER/CBER",
            },
            "reports": [
                {"generated_at": "2026-12-01T00:00:00+00:00", "findings": [
                    {"finding_id": "f1", "rule_id": "FDA-CRIT-1306"},
                    {"finding_id": "f2", "rule_id": "PDF-OTHER"},
                ]},
            ],
        },
        {
            "metadata": {
                "project": "Project EU", "product": "Drug B",
                "application": "MAA 456", "authority": "EMA",
            },
            "reports": [{"generated_at": "2026-12-02", "findings": [
                {"finding_id": "f3", "rule_id": "FDA-CRIT-1306"},
            ]}],
        },
    ]
    result = assess_portfolio_impact(event, projects, candidates)
    assert result["matched_application_count"] == 1
    assert result["candidate_applications"][0]["application"] == "NDA 123"
    assert result["candidate_applications"][0]["version_scope"] == (
        "Unverified, project version not recorded"
    )
    assert result["historical_snapshot_match_count"] == 1
    assert result["historical_submission_evidence"][0]["impacted_rule_ids_observed"] == [
        "FDA-CRIT-1306"
    ]


def test_ich_source_impact_can_span_authority_portfolio_projects():
    from open_ectd_validator.change_impact import assess_portfolio_impact

    event = _event(source_id="ICH_ECTD_322", authority="ICH", affected_versions=[])
    projects = [
        {"metadata": {"project": "FDA", "application": "NDA", "authority": "FDA"},
         "reports": []},
        {"metadata": {"project": "EMA", "application": "MAA", "authority": "EMA"},
         "reports": []},
        {"metadata": {"project": "Unknown", "application": "X", "authority": "Unspecified"},
         "reports": []},
    ]
    result = assess_portfolio_impact(event, projects, [{"rule_id": "SEQ-001"}])
    assert result["matched_application_count"] == 2
