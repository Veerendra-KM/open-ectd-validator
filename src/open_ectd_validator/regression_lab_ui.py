"""Desktop interface for running local rule regression fixtures."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QFileDialog, QInputDialog,
)

from .regression_lab import (
    apply_approved_profile_patch, approve_release, empty_laboratory,
    generate_fixture_manifest, load_laboratory, render_regression_html,
    run_regression_suite, save_laboratory, store_regression_run,
)


def default_laboratory_path() -> Path:
    return Path.home() / ".open-ectd-validator" / "regression-lab" / "laboratory.json"


class RegressionLaboratoryDialog(QDialog):
    def __init__(self, draft: dict, parent=None, laboratory_path: str | Path | None = None,
                 profile_directory: str | Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Automated Rule Regression Laboratory")
        self.resize(1050, 760)
        self.draft = draft
        self.laboratory_path = Path(laboratory_path or default_laboratory_path())
        self.profile_directory = Path(profile_directory or Path(__file__).resolve().parents[2] / "profiles")
        self.laboratory = load_laboratory(self.laboratory_path)
        self.latest_report = None
        self.latest_release_id = None

        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Runs an allow-listed declarative predicate against local fixture folders. "
            "No Python code from a rule or fixture is executed. Fixture labels and historical "
            "findings are reviewer-supplied evidence, not regulatory ground truth."
        ))
        self.rule_json = QPlainTextEdit()
        self.rule_json.setPlainText(json.dumps(
            draft.get("executable_rule") or {
                "rule_id": draft["rule_id"], "severity": draft.get("severity", "ERROR"),
                "message": draft["title"],
                "predicate": {"operator": "path_missing", "path": "replace-with-relative-path"},
            }, indent=2
        ))
        self.rule_json.setMaximumHeight(150)
        root.addWidget(QLabel("Proposed executable rule (JSON, allow-listed predicate only)"))
        root.addWidget(self.rule_json)
        self.old_rule_json = QPlainTextEdit()
        self.old_rule_json.setPlaceholderText("Optional old declarative rule JSON. Leave blank to use imported historical finding IDs as the baseline.")
        self.old_rule_json.setMaximumHeight(110)
        root.addWidget(QLabel("Old executable rule JSON (optional)"))
        root.addWidget(self.old_rule_json)

        fixture_form = QFormLayout()
        self.fixture_root = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_fixtures)
        browse_row = QHBoxLayout()
        browse_row.addWidget(self.fixture_root)
        browse_row.addWidget(browse)
        fixture_form.addRow("Historical fixture root", browse_row)
        root.addLayout(fixture_form)

        self.cases = QTableWidget(0, 4)
        self.cases.setHorizontalHeaderLabels(["Case ID", "Expected", "Fixture directory (relative)", "Historical finding IDs"])
        self.cases.setRowCount(len(draft.get("regression_spec", {}).get("cases", [])))
        for row, case in enumerate(draft.get("regression_spec", {}).get("cases", [])):
            values = [case.get("case_id", ""), case.get("expected", "Pass"), "", ""]
            for col, value in enumerate(values):
                self.cases.setItem(row, col, QTableWidgetItem(str(value)))
        self.cases.resizeColumnsToContents()
        root.addWidget(self.cases)

        actions = QHBoxLayout()
        for label, callback in (
            ("Run regression suite", self.run_suite),
            ("Export evidence HTML", self.export_html),
            ("Approve release", self.approve),
            ("Apply approved profile update", self.apply_update),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)
        root.addLayout(actions)
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        root.addWidget(self.summary)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        root.addWidget(close)

    def browse_fixtures(self):
        folder = QFileDialog.getExistingDirectory(self, "Select historical fixture root")
        if folder:
            self.fixture_root.setText(folder)

    def _manifest(self):
        paths, baseline = {}, {}
        for row in range(self.cases.rowCount()):
            case_id = self.cases.item(row, 0).text().strip()
            expected = self.cases.item(row, 1).text().strip()
            fixture = self.cases.item(row, 2).text().strip()
            historical = self.cases.item(row, 3).text().strip()
            if not case_id or not fixture:
                raise ValueError(f"Case row {row + 1} requires a case ID and fixture directory.")
            paths[case_id] = fixture
            baseline[case_id] = [value.strip() for value in historical.split(",") if value.strip()]
        spec = {"rule_id": self.draft["rule_id"], "cases": [
            {"case_id": self.cases.item(row, 0).text().strip(),
             "expected": self.cases.item(row, 1).text().strip()}
            for row in range(self.cases.rowCount())
        ]}
        return generate_fixture_manifest(spec, paths, baseline)

    def run_suite(self):
        try:
            rule = json.loads(self.rule_json.toPlainText())
            manifest = self._manifest()
            if not self.fixture_root.text().strip():
                raise ValueError("Select a historical fixture root.")
            old_text = self.old_rule_json.toPlainText().strip()
            old_rule = json.loads(old_text) if old_text else None
            report = run_regression_suite(
                manifest=manifest, fixture_root=self.fixture_root.text().strip(),
                proposed_rule=rule, old_rule=old_rule, draft_record=self.draft,
            )
            store_regression_run(self.laboratory, report)
            save_laboratory(self.laboratory, self.laboratory_path)
            self.latest_report = report
            self.summary.setPlainText(json.dumps({
                "run_id": report["run_id"], "fixtures": report["fixture_count"],
                "counts": report["counts"], "false_positives": report["false_positive_count"],
                "false_negatives": report["false_negative_count"],
                "unexpected_findings": report["unexpected_finding_count"],
                "release_candidate": report["release_candidate"],
            }, indent=2))
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Regression run blocked", str(exc))

    def export_html(self):
        if not self.latest_report:
            QMessageBox.information(self, "Run required", "Run the regression suite before exporting evidence.")
            return
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export regression evidence", "rule-regression-evidence.html",
            "HTML report (*.html)",
        )
        if destination:
            Path(destination).write_text(render_regression_html(self.latest_report), encoding="utf-8")

    def approve(self):
        if not self.latest_report:
            QMessageBox.information(self, "Run required", "Run the regression suite first.")
            return
        if self.draft.get("draft_status") != "Approved":
            QMessageBox.warning(self, "Studio approval required",
                                "The rule draft must first receive independent approval in the Rule Change Studio.")
            return
        reviewer, ok = QInputDialog.getText(self, "Release reviewer", "Independent release reviewer:")
        if not ok:
            return
        note, ok = QInputDialog.getText(self, "Release note", "Release approval rationale:")
        if not ok:
            return
        try:
            release = approve_release(self.laboratory, self.latest_report["run_id"],
                                      reviewer=reviewer, note=note)
            self.latest_release_id = release["release_id"]
            save_laboratory(self.laboratory, self.laboratory_path)
            self.summary.appendPlainText("\nRelease approved: " + release["release_id"])
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Release approval blocked", str(exc))

    def apply_update(self):
        if not self.latest_release_id:
            QMessageBox.information(self, "Release approval required",
                                    "Approve a clean regression run before applying a profile update.")
            return
        profile_path = self.profile_directory / self.draft["profile_path"]
        try:
            release = apply_approved_profile_patch(
                self.laboratory, self.latest_release_id, profile_path
            )
            save_laboratory(self.laboratory, self.laboratory_path)
            self.summary.appendPlainText(
                "\nProfile updated: " + release["profile_path"] +
                "\nBackup created: " + release["backup_path"]
            )
            QMessageBox.information(self, "Controlled profile update",
                                    "Approved executable rule added to the existing profile. A backup was created.")
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Profile update blocked", str(exc))
