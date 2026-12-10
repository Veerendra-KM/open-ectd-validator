import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from open_ectd_validator.change_management import RegulatoryChangeDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_change_management_dialog_loads_sources_and_existing_events(tmp_path):
    _app()
    register = tmp_path / "changes.json"
    dialog = RegulatoryChangeDialog(register_path=register)
    assert dialog.source.count() >= 8
    assert dialog.authority.count() >= 6
    assert dialog.events_table.rowCount() == 0
    assert dialog.source_url.text().startswith("https://")
    dialog.close()


def test_change_management_dialog_can_record_and_assess_change(tmp_path, monkeypatch):
    _app()
    register = tmp_path / "changes.json"
    monkeypatch.setattr(
        "open_ectd_validator.change_management.QMessageBox.information",
        lambda *_args: None,
    )
    dialog = RegulatoryChangeDialog(register_path=register)
    index = dialog.source.findData("FDA_CRITERIA_47")
    dialog.source.setCurrentIndex(index)
    dialog.authority.setCurrentText("FDA")
    dialog.title.setText("FDA validation criteria 4.7 update")
    dialog.change_type.setCurrentText("Validation criteria update")
    dialog.published_date.setText("2026-10-01")
    dialog.effective_date.setText("2026-10-16")
    dialog.previous_version.setText("4.6")
    dialog.new_version.setText("4.7")
    dialog.affected_versions.setText("eCTD 3.2.2, US M1 3.3")
    dialog.summary.setPlainText("New criteria version issued by the authority.")
    dialog.save_change()
    assert register.exists()
    assert dialog.events_table.rowCount() == 1
    event = dialog.register["events"][0]
    assert event["status"] == "Impact Assessed"
    assert event["impact_assessment"]["candidate_rule_impacts"]
    assert "FDA-ECTD-3.2.2" in event["impact_assessment"]["affected_profiles"]
    dialog.close()
