from pathlib import Path

import pytest

from open_ectd_validator.profiles import load_profile


ROOT = Path(__file__).resolve().parents[1]
FDA_PROFILE = ROOT / "profiles" / "fda_ectd_3_2_2.yaml"
FDA_V4_PROFILE = ROOT / "profiles" / "fda_ectd_4_0.yaml"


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


def test_fda_v4_profile_loads_as_reference_catalogue_only() -> None:
    profile = load_profile(FDA_V4_PROFILE)
    assert profile.profile_id == "FDA-ECTD-4.0"
    assert profile.ectd_version == "4.0"
    assert profile.module_1_version == "FDA Regional eCTD v4.0 IG 1.9"
    assert profile.sources["fda_validation_criteria"]["version"].startswith("1.7")
    statuses = {rule.rule_id: rule.status for rule in profile.rules}
    assert statuses["ICH-ECTD4-MSG-001"] == "partial_infrastructure"
    assert statuses["ICH-ECTD4-CV-001"] == "partial_infrastructure"
    assert statuses["FDA-ECTD4-M1-001"] == "not_implemented"
    assert statuses["FDA-ECTD4-VAL-001"] == "not_implemented"
    assert all(
        rule.regulatory_criterion or rule.status == "implemented_generic"
        for rule in profile.rules
    )


def test_fda_v4_profile_does_not_claim_v3_specific_rule_support() -> None:
    profile = load_profile(FDA_V4_PROFILE)
    rule_ids = {rule.rule_id for rule in profile.rules}
    assert "FDA-CRIT-0002" not in rule_ids
    assert "FDA-ECTD4-VAL-001" in rule_ids
    assert "ICH-ECTD4-MSG-001" in rule_ids
    assert "FDA-ECTD4-M1-001" in rule_ids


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


def test_profile_rejects_duplicate_rule_ids(tmp_path: Path) -> None:
    invalid = tmp_path / "duplicate-rule.yaml"
    invalid.write_text(
        "profile_id: test\nname: Test\nauthority: Test\nectd_version: '3'\n"
        "module_1_version: '1'\ndescription: Test\n"
        "sources:\n  source: {title: Source, version: '1', url: 'https://example.test'}\n"
        "rules:\n"
        "  - rule_id: R1\n    title: First\n    status: planned\n"
        "    regulatory_criterion: true\n    description: First rule\n"
        "    source_ids: [source]\n"
        "  - rule_id: R1\n    title: Duplicate\n    status: planned\n"
        "    regulatory_criterion: true\n    description: Duplicate rule\n"
        "    source_ids: [source]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unique"):
        load_profile(invalid)


REGIONAL_PROFILES = [
    ROOT / "profiles" / "eu_ectd_3_2_2.yaml",
    ROOT / "profiles" / "eu_ectd_4_0.yaml",
    ROOT / "profiles" / "health_canada_ectd_3_2_2.yaml",
    ROOT / "profiles" / "australia_ectd_3_2_2.yaml",
    ROOT / "profiles" / "australia_ectd_4_0.yaml",
    ROOT / "profiles" / "japan_ectd_4_0.yaml",
]


@pytest.mark.parametrize("profile_path", REGIONAL_PROFILES, ids=lambda path: path.stem)
def test_regional_profiles_load_and_keep_regulatory_rules_unimplemented(profile_path: Path) -> None:
    profile = load_profile(profile_path)
    assert profile.profile_id
    assert profile.ectd_version in {"3.2.2", "4.0"}
    assert profile.sources
    assert profile.rules
    assert all(rule.status in {"not_implemented", "planned", "partial_infrastructure", "implemented_generic", "implemented_independent_precheck"} for rule in profile.rules)
    assert all(
        rule.regulatory_criterion or rule.status == "implemented_generic"
        for rule in profile.rules
    )
    assert all(rule.source_ids for rule in profile.rules)


def test_regional_profiles_do_not_inherit_us_fda_criterion_2() -> None:
    for profile_path in REGIONAL_PROFILES:
        profile = load_profile(profile_path)
        assert all(rule.rule_id != "FDA-CRIT-0002" for rule in profile.rules)


def test_eu_v3_profile_marks_only_limited_regional_prechecks_as_implemented() -> None:
    profile = load_profile(ROOT / "profiles" / "eu_ectd_3_2_2.yaml")
    statuses = {rule.rule_id: rule.status for rule in profile.rules}
    assert statuses["EU-M1-001"] == "implemented_independent_precheck"
    assert statuses["DTD-001"] == "implemented_generic"
    assert statuses["DTD-002"] == "implemented_independent_precheck"
    assert statuses["EU-VAL-001"] == "not_implemented"
    assert statuses["EU-FMT-001"] == "not_implemented"


def test_profile_loads_and_validates_declarative_executable_rule(tmp_path: Path) -> None:
    profile_path = tmp_path / "declarative.yaml"
    profile_path.write_text(
        "profile_id: TEST\nname: Test\nauthority: Test\nectd_version: '3.2.2'\n"
        "module_1_version: '1'\ndescription: Test\n"
        "sources:\n  SRC: {title: Spec, version: '1', url: 'https://example.org/spec'}\n"
        "rules:\n  - rule_id: RULE-01\n    title: Test rule\n"
        "    status: implemented_independent_precheck\n    regulatory_criterion: true\n"
        "    description: Test\n    source_ids: [SRC]\n"
        "    executable_rule:\n      rule_id: RULE-01\n      severity: ERROR\n"
        "      message: Missing file\n      predicate: {operator: path_missing, path: test.xml}\n",
        encoding="utf-8",
    )
    profile = load_profile(profile_path)
    assert profile.rules[0].executable_rule["predicate"]["operator"] == "path_missing"


def test_profile_rejects_unapproved_executable_predicate(tmp_path: Path) -> None:
    profile_path = tmp_path / "unsafe-predicate.yaml"
    profile_path.write_text(
        "profile_id: TEST\nname: Test\nauthority: Test\nectd_version: '3.2.2'\n"
        "module_1_version: '1'\ndescription: Test\n"
        "sources:\n  SRC: {title: Spec, version: '1', url: 'https://example.org/spec'}\n"
        "rules:\n  - rule_id: RULE-01\n    title: Test rule\n"
        "    status: implemented_independent_precheck\n    regulatory_criterion: true\n"
        "    description: Test\n    source_ids: [SRC]\n"
        "    executable_rule:\n      rule_id: RULE-01\n      predicate: {operator: python_eval, path: x}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unsupported predicate"):
        load_profile(profile_path)
