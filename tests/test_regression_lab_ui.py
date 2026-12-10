import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from open_ectd_validator.regression_lab_ui import RegressionLaboratoryDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_regression_laboratory_runs_and_persists_fixture_report(tmp_path):
    _app()
    fixture_root = tmp_path / "fixtures"
    (fixture_root / "good").mkdir(parents=True)
    (fixture_root / "bad").mkdir()
    (fixture_root / "good" / "regional.xml").write_text("<root/>", encoding="utf-8")
    rule = {
        "rule_id": "TEST-001", "severity": "ERROR",
        "message": "Missing regional file",
        "predicate": {"operator": "path_missing", "path": "regional.xml"},
    }
    draft = {
        "draft_id": "RULE-TEST", "version": 1, "draft_status": "Draft",
        "rule_id": "TEST-001", "title": "Regional file check",
        "severity": "ERROR", "profile_path": "test.yaml", "profile_id": "TEST",
        "executable_rule": rule,
        "regression_spec": {"cases": [
            {"case_id": "GOOD", "expected": "Pass"},
            {"case_id": "BAD", "expected": "Fail"},
        ]},
    }
    dialog = RegressionLaboratoryDialog(
        draft, laboratory_path=tmp_path / "laboratory.json",
        profile_directory=tmp_path,
    )
    dialog.fixture_root.setText(str(fixture_root))
    dialog.cases.item(0, 2).setText("good")
    dialog.cases.item(1, 2).setText("bad")
    dialog.run_suite()
    assert dialog.latest_report is not None
    assert dialog.latest_report["release_candidate"] is True
    assert (tmp_path / "laboratory.json").exists()
    dialog.close()
