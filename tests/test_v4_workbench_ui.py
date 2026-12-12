import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from open_ectd_validator.v4_workbench_ui import V4PackageWorkbenchDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_v4_package_workbench_builds_schema_and_cv_tabs():
    _app()
    dialog = V4PackageWorkbenchDialog()
    assert dialog.tabs.count() == 2
    assert dialog.tabs.tabText(0) == "Message schemas"
    assert dialog.tabs.tabText(1) == "Controlled vocabularies"
    assert dialog.package_root is None
    assert dialog.vocabulary_registry.versions() == {}
    dialog.close()
