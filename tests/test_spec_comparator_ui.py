import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from open_ectd_validator.spec_comparator_ui import SpecificationComparatorDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_comparator_dialog_compares_and_populates_sections(tmp_path):
    _app()
    old = tmp_path / "old.md"
    new = tmp_path / "new.md"
    old.write_text("# 1 Scope\nCriterion FDA-CRIT-0002 is High.\n", encoding="utf-8")
    new.write_text("# 1 Scope\nCriterion FDA-CRIT-0002 is Critical.\n", encoding="utf-8")
    dialog = SpecificationComparatorDialog()
    dialog.old_path.setText(str(old))
    dialog.new_path.setText(str(new))
    dialog.compare()
    assert dialog.report is not None
    assert dialog.sections.rowCount() == 1
    assert "changed sections" in dialog.summary.text()
    assert "FDA-CRIT-0002" in dialog.summary.text()
    assert dialog.classifications.rowCount() == 1
    assert "modified_validation_criterion" in dialog.classifications.item(0, 0).text()
    assert "Criterion FDA-CRIT-0002 is High." in dialog.details.toPlainText()
    dialog.close()


def test_comparator_dialog_requires_documents_before_export(tmp_path, monkeypatch):
    _app()
    dialog = SpecificationComparatorDialog()
    messages = []
    monkeypatch.setattr(
        "open_ectd_validator.spec_comparator_ui.QMessageBox.information",
        lambda *args: messages.append(args[2]),
    )
    dialog.export("json")
    assert messages and "Run a comparison" in messages[0]
    dialog.close()
