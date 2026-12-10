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
    assert dialog._tables["FDA criteria"].rowCount() == 2
    assert dialog._tables["CTD hierarchy"].rowCount() == 5
    dialog.close()


def test_search_filters_records_across_all_knowledge_tabs():
    _app()
    dialog = RegulatoryKnowledgeExplorer()
    dialog.search.setText("Health Canada")
    assert dialog._tables["Authorities"].rowCount() >= 1
    assert dialog._tables["FDA criteria"].rowCount() == 0
    dialog.search.clear()
    assert dialog._tables["FDA criteria"].rowCount() == 2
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
