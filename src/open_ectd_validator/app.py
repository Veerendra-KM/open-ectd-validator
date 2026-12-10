"""Minimal desktop entry point for Open eCTD Validator."""

import json
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QCheckBox,
    QFileDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QVBoxLayout,
    QWidget,
)

from .report import build_report, write_csv_report, write_html_report, write_json_report
from .dashboard import build_dashboard_metrics, DEFAULT_SCORE_CONFIG
from .history import load_report_history, save_report_snapshot
from .resolution import (
    attach_resolutions, compare_reports, default_store_path,
    load_resolutions, save_resolutions, update_resolution,
)
from .validator import validate_submission


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Open eCTD Validator")
        self.resize(900, 660)

        self.selected_folder: Path | None = None
        self.selected_xsd: Path | None = None
        self.selected_eu_dtd: Path | None = None
        self.selected_xml_target: Path | None = None
        self.last_report: dict | None = None
        self.folder_label = QLabel("No submission folder selected")
        self.schema_label = QLabel("XSD: not selected")
        self.eu_dtd_label = QLabel("EU regional DTD: not selected")
        self.eu_m1_precheck = QCheckBox("Run EU eCTD v3.2.2 / M1 v3.1.1 pre-check")
        self.eu_m1_precheck.setToolTip("Checks eu-regional.xml in each detected sequence and validates it against a selected local EU regional DTD when provided. This is not full EU Validation Criteria v8.2 validation.")
        self.target_label = QLabel("XML target: not selected")
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        self.fda_criterion_2 = QCheckBox("Run FDA eCTD v3.2.2 criterion 2 pre-check (US DTD 3.3)")
        self.fda_criterion_2.setToolTip("Checks for us-regional.xml in each detected sequence. This is an independent presence pre-check, not full FDA validation.")

        choose_button = QPushButton("Choose submission folder")
        choose_button.clicked.connect(self.choose_folder)

        target_button = QPushButton("Choose XML document for XSD validation")
        target_button.clicked.connect(self.choose_xml_target)

        schema_button = QPushButton("Choose local XSD")
        schema_button.clicked.connect(self.choose_schema)

        eu_dtd_button = QPushButton("Choose local EU regional DTD")
        eu_dtd_button.clicked.connect(self.choose_eu_dtd)

        validate_button = QPushButton("Run available checks")
        validate_button.clicked.connect(self.run_validation)

        export_html_button = QPushButton("Export HTML report")
        export_html_button.clicked.connect(lambda: self.export_report("html"))
        export_csv_button = QPushButton("Export CSV findings")
        export_csv_button.clicked.connect(lambda: self.export_report("csv"))
        export_json_button = QPushButton("Export JSON report")
        export_json_button.clicked.connect(lambda: self.export_report("json"))
        review_button = QPushButton("Manage reviewer decisions")
        review_button.clicked.connect(self.manage_resolutions)
        compare_button = QPushButton("Compare with previous JSON report")
        compare_button.clicked.connect(self.compare_with_previous)
        dashboard_button = QPushButton("Open validation intelligence dashboard")
        dashboard_button.clicked.connect(self.show_dashboard)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Open eCTD Validator  |  Version 0.4.0 development build"))
        layout.addWidget(self.folder_label)
        layout.addWidget(choose_button)
        layout.addWidget(self.target_label)
        layout.addWidget(target_button)
        layout.addWidget(self.schema_label)
        layout.addWidget(schema_button)
        layout.addWidget(self.fda_criterion_2)
        layout.addWidget(self.eu_dtd_label)
        layout.addWidget(eu_dtd_button)
        layout.addWidget(self.eu_m1_precheck)
        layout.addWidget(validate_button)
        layout.addWidget(export_html_button)
        layout.addWidget(export_csv_button)
        layout.addWidget(export_json_button)
        layout.addWidget(review_button)
        layout.addWidget(compare_button)
        layout.addWidget(dashboard_button)
        layout.addWidget(self.results)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select eCTD submission folder")
        if folder:
            self.selected_folder = Path(folder)
            self.last_report = None
            self.folder_label.setText(str(self.selected_folder))
            self.results.clear()

    def choose_xml_target(self) -> None:
        xml_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select XML document to validate",
            str(self.selected_folder or Path.home()),
            "XML files (*.xml);;All files (*)",
        )
        if xml_file:
            self.selected_xml_target = Path(xml_file)
            self.target_label.setText(f"XML target: {self.selected_xml_target}")

    def choose_schema(self) -> None:
        schema, _ = QFileDialog.getOpenFileName(
            self,
            "Select local XML Schema",
            "",
            "XML Schema (*.xsd);;All files (*)",
        )
        if schema:
            self.selected_xsd = Path(schema)
            self.schema_label.setText(f"XSD: {self.selected_xsd}")

    def choose_eu_dtd(self) -> None:
        dtd_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select EU regional DTD (eu-regional.dtd)",
            "",
            "DTD files (*.dtd);;All files (*)",
        )
        if dtd_file:
            self.selected_eu_dtd = Path(dtd_file)
            self.eu_dtd_label.setText(f"EU regional DTD: {self.selected_eu_dtd}")

    def run_validation(self) -> None:
        if self.selected_folder is None:
            QMessageBox.information(self, "Select a folder", "Choose a submission folder first.")
            return

        try:
            findings = validate_submission(
                self.selected_folder,
                self.selected_xsd,
                self.selected_xml_target,
                include_fda_criterion_2=self.fda_criterion_2.isChecked(),
                include_eu_m1_precheck=self.eu_m1_precheck.isChecked(),
                eu_dtd_path=self.selected_eu_dtd,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Inspection failed", str(exc))
            return

        self.last_report = build_report(findings, self.selected_folder)
        try:
            store = load_resolutions(default_store_path(self.selected_folder))
            self.last_report["findings"] = attach_resolutions(self.last_report["findings"], store)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Reviewer sidecar unavailable", str(exc))
        try:
            save_report_snapshot(self.selected_folder, self.last_report)
        except OSError as exc:
            QMessageBox.warning(self, "History snapshot unavailable", str(exc))
        summary = self.last_report["summary"]
        header = (
            f"Validation completed: {summary['total_findings']} finding(s) | "
            f"Errors: {summary['errors']} | Warnings: {summary['warnings']} | "
            f"Info: {summary['information']}\\n"
            "Only selected and implemented checks are represented. This is not "
            "confirmation of full eCTD compliance.\\n\\n"
        )
        if not findings:
            self.results.setPlainText(
                header + "No findings from the currently implemented checks."
            )
            return

        lines = [
            f"[{item.severity}] {item.rule_id} | {item.path or '(no path)'}"
            + (f" | line {item.line}, column {item.column}" if item.line else "")
            + f"\\n{item.message}\\n"
            + f"Recommendation: {item.recommendation or 'Review the finding.'}"
            for item in findings
        ]
        self.results.setPlainText(header + "\\n\\n".join(lines))


    def manage_resolutions(self) -> None:
        if self.last_report is None or self.selected_folder is None:
            QMessageBox.information(self, "No findings", "Run validation before managing reviewer decisions.")
            return
        findings = self.last_report.get("findings", [])
        if not findings:
            QMessageBox.information(self, "No findings", "There are no findings to review in this report.")
            return
        sidecar = default_store_path(self.selected_folder)
        try:
            store = load_resolutions(sidecar)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Cannot load reviewer decisions", str(exc))
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Finding review and resolution")
        dialog.resize(650, 430)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        finding_picker = QComboBox()
        for item in findings:
            label = f"[{item.get('severity')}] {item.get('rule_id')} | {item.get('path') or '(no path)'} | {item.get('finding_id')}"
            finding_picker.addItem(label, item.get("finding_id"))
        status_picker = QComboBox()
        status_picker.addItems(["Open", "In Review", "Resolved", "Accepted"])
        reviewer_input = QLineEdit()
        comment_input = QPlainTextEdit()
        comment_input.setPlaceholderText("Reviewer comments or investigation notes")
        note_input = QPlainTextEdit()
        note_input.setPlaceholderText("Resolution rationale or acceptance justification")
        form.addRow("Finding", finding_picker)
        form.addRow("Status", status_picker)
        form.addRow("Reviewer", reviewer_input)
        form.addRow("Comment", comment_input)
        form.addRow("Resolution note", note_input)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        layout.addWidget(buttons)

        def load_selected(index: int) -> None:
            finding_id = finding_picker.itemData(index)
            current = store.get("resolutions", {}).get(finding_id, {})
            status_picker.setCurrentText(current.get("status", "Open"))
            reviewer_input.setText(current.get("reviewer", ""))
            comment_input.setPlainText(current.get("comment", ""))
            note_input.setPlainText(current.get("resolution_note", ""))

        def save_selected() -> None:
            nonlocal store
            finding_id = finding_picker.currentData()
            store = update_resolution(
                store,
                finding_id,
                status=status_picker.currentText(),
                reviewer=reviewer_input.text(),
                comment=comment_input.toPlainText(),
                resolution_note=note_input.toPlainText(),
            )
            try:
                save_resolutions(store, sidecar)
            except OSError as exc:
                QMessageBox.critical(dialog, "Save failed", str(exc))
                return
            if self.last_report is not None:
                self.last_report["findings"] = attach_resolutions(
                    self.last_report.get("findings", []), store
                )
            QMessageBox.information(dialog, "Saved", "Reviewer decision saved outside the submission folder.")
            dialog.accept()

        finding_picker.currentIndexChanged.connect(load_selected)
        buttons.accepted.connect(save_selected)
        buttons.rejected.connect(dialog.reject)
        load_selected(0)
        dialog.exec()

    def compare_with_previous(self) -> None:
        if self.last_report is None:
            QMessageBox.information(self, "No current report", "Run validation before comparing reports.")
            return
        source, _ = QFileDialog.getOpenFileName(
            self, "Select previous JSON validation report", "",
            "JSON reports (*.json);;All files (*)",
        )
        if not source:
            return
        try:
            previous = json.loads(Path(source).read_text(encoding="utf-8"))
            comparison = compare_reports(previous, self.last_report)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Comparison failed", str(exc))
            return
        destination, _ = QFileDialog.getSaveFileName(
            self, "Save before-and-after comparison", "ectd-quality-comparison.json",
            "JSON comparison (*.json)",
        )
        if not destination:
            return
        try:
            Path(destination).write_text(json.dumps(comparison, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(
            self, "Comparison exported",
            f"New: {len(comparison['new_findings'])} | Persistent: {len(comparison['persistent_findings'])} | Not reproduced: {len(comparison['resolved_or_not_reproduced'])}\\n\\n{destination}",
        )

    def show_dashboard(self) -> None:
        if self.last_report is None or self.selected_folder is None:
            QMessageBox.information(self, "No report available", "Run validation before opening the dashboard.")
            return
        history = load_report_history(self.selected_folder)
        if not history:
            history = [self.last_report]
        try:
            store = load_resolutions(default_store_path(self.selected_folder))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Reviewer data unavailable", str(exc))
            store = {"resolutions": {}}
        metrics = build_dashboard_metrics(history, store, DEFAULT_SCORE_CONFIG)
        dialog = QDialog(self)
        dialog.setWindowTitle("Validation Intelligence Dashboard")
        dialog.resize(900, 680)
        layout = QVBoxLayout(dialog)
        score = metrics["quality_score"]
        score_label = QLabel()
        layout.addWidget(score_label)
        score_form = QFormLayout()
        score_inputs = {"severity_weights": {}, "status_multipliers": {}}
        for group, values in score["configuration"].items():
            for key, value in values.items():
                control = QDoubleSpinBox()
                control.setRange(0.0, 100.0)
                control.setDecimals(2)
                control.setValue(float(value))
                score_inputs[group][key] = control
                score_form.addRow(f"{group.replace('_', ' ').title()} · {key}", control)
        layout.addLayout(score_form)

        def refresh_score() -> None:
            config = {
                group: {key: control.value() for key, control in values.items()}
                for group, values in score_inputs.items()
            }
            updated = build_dashboard_metrics(history, store, config)["quality_score"]
            score_label.setText(
                f"Selected-check quality score: {updated['score']:.1f}/100  |  "
                f"{updated['label']}  |  {updated['method']}"
            )

        refresh_button = QPushButton("Recalculate score with these weights")
        refresh_button.clicked.connect(refresh_score)
        layout.addWidget(refresh_button)
        refresh_score()
        layout.addWidget(QLabel(
            f"Runs: {metrics['run_count']} | Latest findings: {metrics['latest']['total_findings']} | "
            f"Errors: {metrics['latest']['errors']} | Warnings: {metrics['latest']['warnings']} | "
            f"Info: {metrics['latest']['information']}"
        ))
        layout.addWidget(QLabel(
            "Reviewer status: " + " | ".join(
                f"{key}: {value}" for key, value in metrics["review_status"].items()
            )
        ))
        sections = [
            ("Sequence trend (run snapshots)", metrics["sequence_trend"], ["run", "sequence", "count"]),
            ("Distribution by CTD module", metrics["by_module"], ["module", "count"]),
            ("Most frequently triggered rules", metrics["top_rules"], ["rule_id", "count"]),
            ("Reviewer workload", metrics["reviewer_workload"], ["reviewer", "assigned", "resolved", "avg_turnaround_hours"]),
            ("Resolution turnaround", metrics["turnaround"], ["status", "count", "avg_hours"]),
        ]
        for title, rows, columns in sections:
            layout.addWidget(QLabel(title))
            table = QTableWidget(len(rows), len(columns))
            table.setHorizontalHeaderLabels([column.replace("_", " ").title() for column in columns])
            for row_index, row in enumerate(rows):
                for column_index, column in enumerate(columns):
                    value = row.get(column, "")
                    if isinstance(value, float):
                        value = f"{value:.1f}"
                    table.setItem(row_index, column_index, QTableWidgetItem(str(value)))
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            table.setMaximumHeight(min(190, 42 + 30 * max(1, len(rows))))
            layout.addWidget(table)
        layout.addWidget(QLabel(
            "Score is a configurable operational indicator derived only from findings produced by selected checks. "
            "It is not a regulatory compliance score, authority acceptance prediction, or certification."
        ))
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.exec()

    def export_report(self, report_format: str) -> None:
        if self.last_report is None:
            QMessageBox.information(
                self, "No report available",
                "Run the available checks before exporting a report.",
            )
            return

        filters = {
            "html": ("HTML report (*.html)", "html"),
            "csv": ("CSV findings (*.csv)", "csv"),
            "json": ("JSON report (*.json)", "json"),
        }
        description, extension = filters[report_format]
        destination, _ = QFileDialog.getSaveFileName(
            self, "Save validation report",
            f"ectd-validation-report.{extension}", description,
        )
        if not destination:
            return

        writers = {
            "html": write_html_report,
            "csv": write_csv_report,
            "json": write_json_report,
        }
        try:
            writers[report_format](self.last_report, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Report export failed", str(exc))
            return

        QMessageBox.information(
            self, "Report exported", f"Report saved to:\\n{destination}"
        )


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
