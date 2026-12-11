from open_ectd_validator.document_impact import (
    build_document_change_impact, render_document_impact_html,
)


def _comparison():
    return {
        "comparison_id": "comparison-1",
        "lifecycle_link": {
            "document_id": "doc-3", "sequence": "0004", "operation": "replace",
            "leaf_id": "leaf-4", "href": "m3/32-body/32s-drug-substance/updated.pdf",
            "modified_file": "m3/32-body/32s-drug-substance/old.pdf",
            "resolved_target": "m3/32-body/32s-drug-substance/old.pdf",
        },
        "original": {"path": "/tmp/m3/old.pdf"},
        "replacement": {"path": "/tmp/m3/new.pdf"},
        "text_comparison": {"changes": [{
            "change_type": "modified", "original_text": ["General properties"],
            "replacement_text": ["3.2.S.1.2 Updated general properties"],
        }]},
        "page_comparison": {"page_details": []},
        "structured_table_comparison": {"changes": [{
            "page": 2, "table_index": 1, "change_type": "table_modified",
            "cell_changes": [{"row": 2, "column": 2, "original": "10", "replacement": "12"}],
        }]},
        "metadata_changes": [],
        "heading_comparison": {"added": [], "removed": [], "modified": []},
    }


def test_maps_document_path_and_explicit_ctd_section():
    result = build_document_change_impact(_comparison())
    assert result["status"] == "candidate_mapping"
    assert result["summary"]["candidate_modules"] == 1
    module = result["candidate_impacts"][0]
    assert module["module_id"] == "M3"
    assert "3.2.S.1.2" in module["candidate_sections"]
    assert "document_path" in module["mapping_basis"]


def test_correlates_findings_by_shared_module_without_claiming_causality():
    findings = [
        {"rule_id": "FDA-CRIT-1085", "severity": "WARNING",
         "message": "Path length", "path": "m3/32-body/file.pdf"},
        {"rule_id": "OTHER", "severity": "INFO",
         "message": "Module issue", "path": "m3/other.xml"},
        {"rule_id": "UNRELATED", "severity": "ERROR",
         "message": "Different module", "path": "m5/report.pdf"},
    ]
    result = build_document_change_impact(_comparison(), findings)
    assert len(result["correlated_findings"]) == 2
    assert {item["correlation_basis"] for item in result["correlated_findings"]} == {
        "same_ctd_module_candidate"
    }
    assert result["candidate_impacts"][0]["correlated_finding_indices"] == [0, 1]
    assert "does not establish causality" in " ".join(result["limitations"])


def test_preserves_unmapped_change_evidence_without_inventing_module():
    comparison = _comparison()
    comparison["lifecycle_link"] = {}
    comparison["original"] = {"path": "/tmp/source.pdf"}
    comparison["replacement"] = {"path": "/tmp/target.pdf"}
    comparison["text_comparison"]["changes"][0]["original_text"] = [
        "General properties"
    ]
    comparison["text_comparison"]["changes"][0]["replacement_text"] = [
        "A change with no explicit CTD location"
    ]
    result = build_document_change_impact(comparison)
    assert result["candidate_impacts"] == []
    assert result["summary"]["unmapped_change_evidence"] is True


def test_html_report_escapes_untrusted_content_and_explains_scope():
    result = build_document_change_impact(_comparison(), [{
        "rule_id": "<script>", "severity": "ERROR",
        "message": "<img src=x onerror=alert(1)>", "path": "m3/file.xml",
    }])
    html = render_document_impact_html(result)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "human review only" in html
