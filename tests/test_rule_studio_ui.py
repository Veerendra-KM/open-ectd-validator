import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
from PySide6.QtWidgets import QApplication

from open_ectd_validator.rule_studio_ui import RuleChangeStudioDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_rule_studio_dialog_creates_and_persists_draft(tmp_path):
    _app()
    path = tmp_path / "studio.json"
    dialog = RuleChangeStudioDialog(studio_path=path)
    index = next(i for i in range(dialog.profile.count())
                 if dialog.profile.itemData(i)["profile_id"] == "FDA-ECTD-3.2.2")
    dialog.profile.setCurrentIndex(index)
    dialog.rule_id.setText("FDA-CRIT-0002")
    dialog.title.setText("FDA regional backbone check")
    dialog.description.setPlainText("Independent pre-check description.")
    dialog.source_ids.setText("fda_validation_criteria")
    dialog.rationale.setPlainText("Verify against the governing specification.")
    dialog.author.setText("Author")
    dialog.save_draft()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["drafts"]) == 1
    draft = saved["drafts"][0]
    assert draft["profile_id"] == "FDA-ECTD-3.2.2"
    assert draft["draft_status"] == "Draft"
    assert dialog.current_id == draft["draft_id"]
    dialog.close()
