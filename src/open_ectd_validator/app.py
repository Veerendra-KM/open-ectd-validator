"""Minimal desktop entry point for Open eCTD Validator."""

import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .report import build_report, write_csv_report, write_html_report, write_json_report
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
