from pathlib import Path

import pytest

from open_ectd_validator.knowledge_base import (
    get_criterion, get_lifecycle_operation, get_module, get_rule_relationship,
    get_term, load_knowledge_base, search_terms,
)


def test_packaged_knowledge_base_loads_and_is_referentially_valid():
    data = load_knowledge_base()
    assert data["knowledge_base_version"] == "1.0.0"
    assert len(data["terms"]) >= 15
    assert [item["number"] for item in data["ctd_modules"]] == ["1", "2", "3", "4", "5"]


def test_ctd_module_hierarchy_distinguishes_regional_module_one():
    module_1 = get_module("M1")
    module_2 = get_module("M2")
    assert module_1["harmonised"] is False
    assert module_2["harmonised"] is True
    assert module_1["sections"][0]["number"] == "1.1"


def test_v322_lifecycle_operations_have_distinct_semantics():
    new = get_lifecycle_operation("new", "3.2.2")
    append = get_lifecycle_operation("append", "3.2.2")
    replace = get_lifecycle_operation("replace", "3.2.2")
    delete = get_lifecycle_operation("delete", "3.2.2")
    assert new["modified_file_required"] is False
    assert append["modified_file_required"] is True
    assert append["content_file_expected"] is True
    assert replace["target_required"] is True
    assert delete["content_file_expected"] is False
    assert delete["modified_file_required"] is True


def test_v322_operations_are_not_assumed_for_v40():
    assert get_lifecycle_operation("replace", "4.0") is None
    v4 = get_lifecycle_operation("context-of-use lifecycle model", "4.0")
    assert v4 is not None
    assert v4["target_required"] is None


def test_fda_criterion_catalogue_is_explicitly_partial_and_versioned():
    data = load_knowledge_base()
    assert "FDA criteria 2 through 7, 1034, 1051, 1068, 1085, 1102, 1136, 1170, 1289 and 1306" in data["catalogue_scope"]
    criterion = get_criterion("1306")
    assert criterion["severity"] == "High"
    assert criterion["effective_date"] == "2022-03-01"
    assert criterion["implementation_status"] == "implemented_independent_precheck"
    assert get_criterion("4")["implementation_status"] == "implemented_independent_precheck"
    assert get_criterion("5")["implementation_status"] == "not_implemented"
    assert get_criterion("1034")["implementation_status"] == "implemented_independent_precheck"
    assert get_criterion("1170")["severity"] == "Medium"
    assert get_criterion("1051")["implementation_status"] == "implemented_independent_precheck"
    assert get_criterion("1085")["severity"] == "Medium"
    assert get_criterion("1102")["effective_date"] == "2008-03-10"
    assert get_criterion("1289")["title"] == "Omitted leaf element title"
    assert get_criterion("9999") is None


def test_rule_relationship_connects_rule_to_concepts_evidence_and_remediation():
    relationship = get_rule_relationship("FDA-CRIT-1306")
    assert "LEAF" in relationship["term_ids"]
    assert "M5" in relationship["module_ids"]
    assert relationship["evidence"]
    assert relationship["remediation"]


def test_term_search_includes_aliases_and_authority_terms():
    assert get_term("LEAF")["preferred_term"] == "Leaf element"
    assert search_terms("modified-file")
    assert any(item.get("authority") == "Health Canada"
               for item in search_terms("REP"))


def test_unknown_term_returns_none_and_empty_search_returns_empty():
    assert get_term("NO-SUCH-TERM") is None
    assert search_terms("   ") == []


def test_loader_rejects_unknown_source_reference(tmp_path: Path):
    data = (Path(__file__).resolve().parents[1] /
            "src/open_ectd_validator/data/regulatory_knowledge_base.yaml").read_text()
    bad = tmp_path / "bad.yaml"
    bad.write_text(data.replace("source_ids: [ICH_M4_R4]", "source_ids: [MISSING_SOURCE]", 1))
    with pytest.raises(ValueError, match="Unknown source IDs"):
        load_knowledge_base(bad)


def test_fda_lifecycle_rules_have_evidence_module_and_source_traceability():
    for rule_id in ("FDA-CRIT-1034", "FDA-CRIT-1068",
                    "FDA-CRIT-1136", "FDA-CRIT-1170"):
        relationship = get_rule_relationship(rule_id)
        assert "LEAF" in relationship["term_ids"]
        assert "M3" in relationship["module_ids"]
        assert relationship["evidence"]
        assert relationship["remediation"]
        assert relationship["source_ids"]


def test_additional_fda_leaf_rules_have_traceability():
    for rule_id in ("FDA-CRIT-1051", "FDA-CRIT-1085",
                    "FDA-CRIT-1102", "FDA-CRIT-1289"):
        relationship = get_rule_relationship(rule_id)
        assert "LEAF" in relationship["term_ids"]
        assert "M3" in relationship["module_ids"]
        assert relationship["evidence"] and relationship["remediation"]
        assert relationship["source_ids"]
