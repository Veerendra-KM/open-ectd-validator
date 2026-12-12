import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from open_ectd_validator.v4_message_ui import V4MessageIntelligenceDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_v4_message_intelligence_dialog_builds_and_starts_without_package():
    _app()
    dialog = V4MessageIntelligenceDialog()
    assert dialog.package_root is None
    assert dialog.message_paths == []
    assert dialog.vocabulary_registry.versions() == {}
    assert dialog.version_input.text() == "1.7"
    assert dialog.schema_picker.count() == 0
    dialog.close()
