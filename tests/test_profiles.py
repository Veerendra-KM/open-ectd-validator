from pathlib import Path

import pytest

from open_ectd_validator.profiles import load_profile


ROOT = Path(__file__).resolve().parents[1]
FDA_PROFILE = ROOT / "profiles" / "fda_ectd_3_2_2.yaml"


def test_fda_profile_loads_with_versioned_metadata() -> None:
    profile = load_profile(FDA_PROFILE)
    assert profile.profile_id == "FDA-ECTD-3.2.2"
    assert profile.ectd_version == "3.2.2"
    assert profile.module_1_version == "3.3"
    assert profile.sources["fda_standards"]["version"]


def test_profile_distinguishes_generic_checks_from_regulatory_criteria() -> None:
    profile = load_profile(FDA_PROFILE)
    sequence_rule = next(rule for rule in profile.rules if rule.rule_id == "SEQ-001")
    criteria_rule = next(rule for rule in profile.rules if rule.rule_id == "FDA-VAL-001")
    assert sequence_rule.status == "implemented_generic"
    assert sequence_rule.regulatory_criterion is False
    assert criteria_rule.status == "not_implemented"
    assert criteria_rule.regulatory_criterion is True
    criterion_2 = next(rule for rule in profile.rules if rule.rule_id == "FDA-CRIT-0002")
    assert criterion_2.status == "implemented_independent_precheck"
    assert criterion_2.regulatory_criterion is True


def test_profile_rejects_unknown_source_reference(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.yaml"
    invalid.write_text(
        "profile_id: test\nname: Test\nauthority: Test\nectd_version: '3'\n"
        "module_1_version: '1'\ndescription: Test\nsources: {}\n"
        "rules:\n  - rule_id: R1\n    title: Rule\n    status: planned\n"
        "    regulatory_criterion: true\n    description: Test\n"
        "    source_ids: [missing]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown source"):
        load_profile(invalid)
