from PySide6.QtWidgets import QApplication

from open_ectd_validator.knowledge_explorer import RegulatoryKnowledgeExplorer


def _app():
    return QApplication.instance() or QApplication([])


def test_knowledge_explorer_builds_all_reference_tabs_and_selects_records():
    _app()
    dialog = RegulatoryKnowledgeExplorer()
    assert dialog.tabs.count() == 6
    assert dialog.tabs.tabText(0) == "FDA criteria"
    assert dialog.tabs.tabText(1) == "Terminology"
    assert dialog.tabs.tabText(2) == "CTD hierarchy"
    assert dialog.tabs.tabText(3) == "Lifecycle"
    assert dialog.tabs.tabText(4) == "Authorities"
    assert dialog.tabs.tabText(5) == "Rule traceability"
    assert dialog._tables["FDA criteria"].rowCount() == 15
    assert dialog._tables["CTD hierarchy"].rowCount() == 5
    dialog.close()


def test_search_filters_records_across_all_knowledge_tabs():
    _app()
    dialog = RegulatoryKnowledgeExplorer()
    dialog.search.setText("Health Canada")
    assert dialog._tables["Authorities"].rowCount() >= 1
    assert dialog._tables["FDA criteria"].rowCount() == 0
    dialog.search.clear()
    assert dialog._tables["FDA criteria"].rowCount() == 15
    dialog.close()


def test_selected_record_displays_full_detail_and_source_button_state():
    _app()
    dialog = RegulatoryKnowledgeExplorer()
    dialog.tabs.setCurrentIndex(0)
    dialog._tables["FDA criteria"].selectRow(0)
    detail = dialog._details["FDA criteria"].toPlainText()
    assert "criterion_id" in detail
    assert dialog.open_source.isEnabled()
    dialog.close()


def test_finding_context_resolves_fda_criterion_modules_terms_and_sources():
    _app()
    finding = {
        "finding_id": "abc123",
        "rule_id": "FDA-CRIT-1306",
        "severity": "ERROR",
        "message": "Unreferenced file",
        "path": "0000/m1/file.pdf",
        "recommendation": "Add or correct the leaf reference.",
        "regulatory_context": {
            "authority": "US FDA CDER/CBER",
            "criterion_id": "1306",
            "criterion_title": "No leaf element for file",
            "regulatory_severity": "High",
            "source_url": "https://www.fda.gov/media/87056/download?attachment=",
        },
    }
    dialog = RegulatoryKnowledgeExplorer(finding_record=finding)
    assert dialog.tabs.count() == 7
    payload = dialog.finding_context_payload
    assert payload["criterion_record"]["criterion_id"] == "1306"
    assert {item["id"] for item in payload["related_ctd_modules"]} == {
        "M1", "M2", "M3", "M4", "M5"
    }
    assert "LEAF" in {item["id"] for item in payload["related_terminology"]}
    assert any(item.get("url", "").startswith("https://www.fda.gov/")
               for item in payload["source_specifications"])
    assert dialog.finding_source_picker.count() >= 1
    dialog.close()


def test_generic_finding_context_does_not_invent_authority_criterion():
    _app()
    finding = {
        "rule_id": "REF-001",
        "severity": "WARNING",
        "message": "Missing referenced file",
        "regulatory_context": {
            "authority": None,
            "criterion_id": None,
            "implementation_scope": "Generic validator classification only.",
        },
    }
    dialog = RegulatoryKnowledgeExplorer(finding_record=finding)
    payload = dialog.finding_context_payload
    assert payload["criterion_record"] is None
    assert payload["rule_relationship"] is None
    assert payload["related_ctd_modules"] == []
    assert payload["source_specifications"] == []
    dialog.close()
