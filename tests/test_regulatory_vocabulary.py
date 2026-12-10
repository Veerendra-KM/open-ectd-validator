from open_ectd_validator.regulatory_vocabulary import (
    FAILURE_MODES,
    OBJECT_TYPES,
    REGULATORY_DOMAINS,
    REMEDIATION_CLASSES,
    RULE_VOCABULARY,
    VOCABULARY_VERSION,
    enrich_finding_record,
)


def test_controlled_vocabulary_has_unique_and_resolvable_labels():
    assert VOCABULARY_VERSION
    assert len(REGULATORY_DOMAINS) >= 10
    assert len(OBJECT_TYPES) >= 10
    assert len(FAILURE_MODES) >= 8
    assert len(REMEDIATION_CLASSES) >= 8


def test_fda_criterion_1306_has_verified_regulatory_context():
    record = enrich_finding_record({
        "rule_id": "FDA-CRIT-1306",
        "severity": "ERROR",
        "message": "Unreferenced file",
        "category": "Regulatory rule",
    })
    context = record["regulatory_context"]
    assert record["category"] == "File checks"
    assert context["authority"] == "US FDA CDER/CBER"
    assert context["criterion_id"] == "1306"
    assert context["validation_group"] == "File checks"
    assert context["regulatory_severity"] == "High"
    assert context["domain"] == "File inventory and placement"
    assert context["object_type"] == "Content file"
    assert context["failure_mode"] == "Submitted object has no valid backbone reference"
    assert context["remediation_class"] == "Add or correct a backbone reference"
    assert "M1-M5" in context["implementation_scope"]
    assert context["source_url"].startswith("https://www.fda.gov/")


def test_fda_criterion_2_maps_to_regional_backbone_domain():
    context = enrich_finding_record({"rule_id": "FDA-CRIT-0002"})["regulatory_context"]
    assert context["criterion_id"] == "2"
    assert context["domain_id"] == "REGIONAL_METADATA"
    assert context["object_type_id"] == "REGIONAL_BACKBONE"
    assert context["regulatory_severity"] == "High"


def test_generic_rules_receive_taxonomy_without_false_regulatory_claim():
    context = enrich_finding_record({"rule_id": "REF-001"})["regulatory_context"]
    assert context["domain_id"] == "FILE_REFERENCE_INTEGRITY"
    assert context["authority"] is None
    assert context["criterion_id"] is None
    assert "not asserted" in context["implementation_scope"]


def test_unknown_rules_are_explicitly_unclassified():
    context = enrich_finding_record({"rule_id": "CUSTOM-999"})["regulatory_context"]
    assert context["domain_id"] == "UNCLASSIFIED"
    assert context["authority"] is None
