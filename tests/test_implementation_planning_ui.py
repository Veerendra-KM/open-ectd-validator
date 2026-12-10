import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from open_ectd_validator.change_impact import empty_change_register, save_change_register
from open_ectd_validator.implementation_planning import build_implementation_plan
from open_ectd_validator.implementation_planning_ui import ImplementationPlanDialog


def _app():
    return QApplication.instance() or QApplication([])


def test_implementation_plan_dialog_assigns_and_persists_task(tmp_path):
    _app()
    comparison = {
        "comparison_id": "CMP-UI-1",
        "semantic_classification": {
            "classifications": [{
                "hunk_index": 0,
                "candidate_rule_ids": ["FDA-CRIT-0002"],
                "classifications": [{
                    "category": "modified_validation_criterion",
                    "evidence": ["current: Criterion revised"],
                }],
            }]
        },
    }
    impact = {
        "source_id": "FDA_VALIDATION_4_7",
        "source_title": "FDA Validation Criteria",
        "candidate_rule_impacts": [{
            "rule_id": "FDA-CRIT-0002",
            "profile_id": "FDA-ECTD-3.2.2",
            "authority": "FDA",
            "source_ids": ["FDA_VALIDATION_4_7"],
        }],
    }
    plan = build_implementation_plan(comparison, impact)
    register = empty_change_register()
    register["events"].append({
        "event_id": "REG-UI-1",
        "status": "New",
        "implementation_plan": plan,
    })
    path = tmp_path / "changes.json"
    save_change_register(register, path)

    dialog = ImplementationPlanDialog("REG-UI-1", path)
    assert dialog.tasks.rowCount() == 1
    dialog.owner.setText("Regulatory rule owner")
    dialog.target_date.setText("2027-01-31")
    dialog.assign_selected()
    saved = __import__("json").loads(path.read_text(encoding="utf-8"))
    task = saved["events"][0]["implementation_plan"]["tasks"][0]
    assert task["owner"] == "Regulatory rule owner"
    assert task["target_date"] == "2027-01-31"
    assert task["status"] == "Assigned"
    assert saved["events"][0]["implementation_plan"]["activation"]["activated"] is False
    dialog.close()
