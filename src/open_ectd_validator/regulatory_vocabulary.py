"""Controlled regulatory vocabulary and criterion metadata.

The vocabulary separates regulatory meaning from executable validation logic.
Only explicitly sourced criterion records are populated as authority-specific
facts; generic concepts are taxonomy labels, not regulatory requirements.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any


VOCABULARY_VERSION = "1.0.0"

REGULATORY_DOMAINS = {
    "BACKBONE_STRUCTURE": "Backbone and sequence structure",
    "FILE_REFERENCE_INTEGRITY": "File reference integrity",
    "FILE_INVENTORY": "File inventory and placement",
    "XML_WELL_FORMEDNESS": "XML well-formedness",
    "SCHEMA_CONFORMANCE": "DTD/XSD schema conformance",
    "REGIONAL_METADATA": "Regional metadata and Module 1",
    "CONTROLLED_VOCABULARY": "Controlled vocabulary",
    "DOCUMENT_FORMAT": "Document format and rendering",
    "DOCUMENT_METADATA": "Document metadata",
    "LIFECYCLE_OPERATIONS": "Lifecycle operations and document reuse",
    "CHECKSUM_INTEGRITY": "Checksum and package integrity",
    "TRANSMISSION": "Transmission and gateway packaging",
    "STUDY_TAGGING": "Study Tagging Files (STF)",
}

OBJECT_TYPES = {
    "SEQUENCE_FOLDER": "Sequence folder",
    "BACKBONE_XML": "Backbone XML",
    "LEAF_REFERENCE": "Leaf reference",
    "CONTENT_FILE": "Content file",
    "REGIONAL_BACKBONE": "Regional backbone",
    "DTD_PACKAGE": "DTD package",
    "XSD_PACKAGE": "XSD package",
    "CONTROLLED_VALUE": "Controlled-vocabulary value",
    "PDF_DOCUMENT": "PDF document",
    "LIFECYCLE_OPERATION": "Lifecycle operation",
    "CHECKSUM_FILE": "Checksum file",
    "TRANSMISSION_PACKAGE": "Transmission package",
    "UNKNOWN": "Unclassified object",
}

FAILURE_MODES = {
    "MISSING_REQUIRED_OBJECT": "Required object is missing",
    "UNREFERENCED_OBJECT": "Submitted object has no valid backbone reference",
    "DANGLING_REFERENCE": "Backbone reference does not resolve to a file",
    "INVALID_XML": "XML is not well-formed",
    "SCHEMA_VIOLATION": "XML does not conform to the selected schema",
    "INVALID_VALUE": "Value is outside the applicable controlled vocabulary",
    "INVALID_LOCATION": "Object is in an invalid package location",
    "INVALID_FORMAT": "File format is not accepted for the applicable location",
    "INVALID_LIFECYCLE": "Lifecycle operation or relationship is inconsistent",
    "INTEGRITY_MISMATCH": "Integrity digest does not match",
    "UNKNOWN": "Failure mode has not been classified",
}

REMEDIATION_CLASSES = {
    "ADD_OR_RESTORE": "Add or restore a required object",
    "ADD_REFERENCE": "Add or correct a backbone reference",
    "REMOVE_OR_RELOCATE": "Remove or relocate an unintended object",
    "CORRECT_XML": "Correct XML content or structure",
    "CORRECT_SCHEMA_PACKAGE": "Select or repair the local schema package",
    "CORRECT_VALUE": "Replace with an applicable controlled value",
    "REPLACE_DOCUMENT": "Replace or regenerate the document",
    "REVIEW_LIFECYCLE": "Review sequence history and lifecycle operations",
    "REGENERATE_CHECKSUM": "Regenerate the applicable checksum",
    "MANUAL_REGULATORY_REVIEW": "Requires review against the governing authority specification",
    "UNKNOWN": "Remediation class has not been classified",
}

# Authority-specific records are deliberately limited to criteria verified
# against the FDA v3.2.2 Validation Criteria 4.7 source.
RULE_VOCABULARY: dict[str, dict[str, Any]] = {
    "FDA-CRIT-0002": {
        "authority": "US FDA CDER/CBER",
        "standard": "eCTD v3.2.2 / US Regional M1 v3.3",
        "criterion_id": "2",
        "criterion_title": "Missing us-regional.xml",
        "validation_group": "File checks",
        "regulatory_severity": "High",
        "effective_date": "2017-04-02",
        "domain_id": "REGIONAL_METADATA",
        "object_type_id": "REGIONAL_BACKBONE",
        "failure_mode_id": "MISSING_REQUIRED_OBJECT",
        "regulatory_impact": "FDA describes High errors as preventing processing and requiring resubmission; the submission is considered not received.",
        "evidence_type": "Sequence-root file-presence inspection",
        "remediation_class_id": "ADD_OR_RESTORE",
        "implementation_scope": "Independent presence pre-check only; does not validate XML content, DTD conformance, or the full regional submission.",
        "source_title": "Specifications for eCTD Validation Criteria",
        "source_version": "4.7 (2026-10-16)",
        "source_url": "https://www.fda.gov/media/87056/download?attachment=",
    },
    "FDA-CRIT-1306": {
        "authority": "US FDA CDER/CBER",
        "standard": "eCTD v3.2.2 / US DTD 3.3",
        "criterion_id": "1306",
        "criterion_title": "No leaf element for file",
        "validation_group": "File checks",
        "regulatory_severity": "High",
        "effective_date": "2022-03-01",
        "domain_id": "FILE_INVENTORY",
        "object_type_id": "CONTENT_FILE",
        "failure_mode_id": "UNREFERENCED_OBJECT",
        "regulatory_impact": "FDA describes High errors as preventing processing and requiring resubmission; the submission is considered not received.",
        "evidence_type": "M1-M5 file inventory compared with local index.xml leaf href references",
        "remediation_class_id": "ADD_REFERENCE",
        "implementation_scope": "Independent scoped pre-check limited to files beneath immediate M1-M5 directories. UTIL resources, sequence-level files, exceptional file classes, and complete FDA inventory semantics are not assessed.",
        "source_title": "Specifications for eCTD Validation Criteria",
        "source_version": "4.7 (2026-10-16)",
        "source_url": "https://www.fda.gov/media/87056/download?attachment=",
    },
}

_RULE_FAMILIES = {
    "SEQ": ("BACKBONE_STRUCTURE", "SEQUENCE_FOLDER", "UNKNOWN", "MANUAL_REGULATORY_REVIEW"),
    "REF": ("FILE_REFERENCE_INTEGRITY", "LEAF_REFERENCE", "DANGLING_REFERENCE", "ADD_REFERENCE"),
    "XML-WF": ("XML_WELL_FORMEDNESS", "BACKBONE_XML", "INVALID_XML", "CORRECT_XML"),
    "XSD": ("SCHEMA_CONFORMANCE", "XSD_PACKAGE", "SCHEMA_VIOLATION", "CORRECT_SCHEMA_PACKAGE"),
    "DTD": ("SCHEMA_CONFORMANCE", "DTD_PACKAGE", "SCHEMA_VIOLATION", "CORRECT_SCHEMA_PACKAGE"),
    "MD5": ("CHECKSUM_INTEGRITY", "CHECKSUM_FILE", "INTEGRITY_MISMATCH", "REGENERATE_CHECKSUM"),
    "EU-M1": ("REGIONAL_METADATA", "REGIONAL_BACKBONE", "MISSING_REQUIRED_OBJECT", "MANUAL_REGULATORY_REVIEW"),
    "EU-FMT": ("DOCUMENT_FORMAT", "CONTENT_FILE", "INVALID_FORMAT", "REPLACE_DOCUMENT"),
    "EU-VAL": ("REGIONAL_METADATA", "UNKNOWN", "UNKNOWN", "MANUAL_REGULATORY_REVIEW"),
}


def _family_for(rule_id: str) -> tuple[str, str, str, str] | None:
    for prefix in sorted(_RULE_FAMILIES, key=len, reverse=True):
        if rule_id == prefix or rule_id.startswith(prefix + "-"):
            return _RULE_FAMILIES[prefix]
    return None


def enrich_finding_record(record: dict[str, Any]) -> dict[str, Any]:
    """Attach controlled vocabulary labels and verified criterion metadata."""
    enriched = dict(record)
    rule_id = str(record.get("rule_id", ""))
    criterion = RULE_VOCABULARY.get(rule_id)
    if criterion:
        metadata = deepcopy(criterion)
        for key in ("domain_id", "object_type_id", "failure_mode_id", "remediation_class_id"):
            label_key = key.removesuffix("_id")
            dictionary = {
                "domain": REGULATORY_DOMAINS,
                "object_type": OBJECT_TYPES,
                "failure_mode": FAILURE_MODES,
                "remediation_class": REMEDIATION_CLASSES,
            }[label_key]
            metadata[label_key] = dictionary[metadata[key]]
        enriched["category"] = criterion["validation_group"]
        enriched["regulatory_context"] = metadata
        return enriched

    family = _family_for(rule_id)
    if family:
        domain_id, object_id, failure_id, remediation_id = family
        enriched["regulatory_context"] = {
            "authority": None,
            "standard": None,
            "criterion_id": None,
            "criterion_title": None,
            "validation_group": REGULATORY_DOMAINS[domain_id],
            "regulatory_severity": None,
            "domain_id": domain_id,
            "domain": REGULATORY_DOMAINS[domain_id],
            "object_type_id": object_id,
            "object_type": OBJECT_TYPES[object_id],
            "failure_mode_id": failure_id,
            "failure_mode": FAILURE_MODES[failure_id],
            "evidence_type": "Validator diagnostic; regulatory criterion mapping not asserted.",
            "remediation_class_id": remediation_id,
            "remediation_class": REMEDIATION_CLASSES[remediation_id],
            "implementation_scope": "Generic validator classification only; authority-specific regulatory mapping is not asserted.",
            "source_title": None,
            "source_version": None,
            "source_url": None,
        }
    else:
        enriched["regulatory_context"] = {
            "authority": None,
            "standard": None,
            "criterion_id": None,
            "criterion_title": None,
            "validation_group": "Unclassified",
            "regulatory_severity": None,
            "domain_id": "UNCLASSIFIED",
            "domain": "Unclassified validation domain",
            "object_type_id": "UNKNOWN",
            "object_type": OBJECT_TYPES["UNKNOWN"],
            "failure_mode_id": "UNKNOWN",
            "failure_mode": FAILURE_MODES["UNKNOWN"],
            "evidence_type": "Validator diagnostic; regulatory mapping not asserted.",
            "remediation_class_id": "UNKNOWN",
            "remediation_class": REMEDIATION_CLASSES["UNKNOWN"],
            "implementation_scope": "No authority-specific mapping is available.",
            "source_title": None,
            "source_version": None,
            "source_url": None,
        }
    return enriched
