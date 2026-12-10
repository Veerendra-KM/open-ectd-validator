"""PySide6 interface for comparing local regulatory specification versions."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from .spec_comparator import (
    compare_specification_versions, write_comparison_csv,
    write_comparison_html, write_comparison_json,
)


class SpecificationComparatorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Regulatory Specification Version Comparator")
        self.resize(1050, 780)
        self.report = None

        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Compare two local versions of an official specification. The tool "
            "preserves file fingerprints and reports text changes and candidate "
            "identifiers. Human review is required to confirm regulatory impact."
        ))
        form = QFormLayout()
        self.old_path = QLineEdit()
        self.new_path = QLineEdit()
        old_row = QHBoxLayout()
        old_row.addWidget(self.old_path)
        old_button = QPushButton("Browse previous version")
        old_button.clicked.connect(lambda: self._browse(self.old_path))
        old_row.addWidget(old_button)
        new_row = QHBoxLayout()
        new_row.addWidget(self.new_path)
        new_button = QPushButton("Browse current version")
        new_button.clicked.connect(lambda: self._browse(self.new_path))
        new_row.addWidget(new_button)
        form.addRow("Previous specification", old_row)
        form.addRow("Current specification", new_row)
        root.addLayout(form)

        compare_button = QPushButton("Compare specification versions")
        compare_button.clicked.connect(self.compare)
        root.addWidget(compare_button)
        self.summary = QLabel("Select two documents to begin.")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        self.sections = QTableWidget(0, 4)
        self.sections.setHorizontalHeaderLabels(
            ["Section", "Change type", "Previous lines", "Current lines"]
        )
        self.sections.setSelectionBehavior(QTableWidget.SelectRows)
        self.sections.setEditTriggers(QTableWidget.NoEditTriggers)
        self.sections.itemSelectionChanged.connect(self.show_section)
        root.addWidget(self.sections)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Select a changed section to inspect the text differences.")
        root.addWidget(self.details)

        exports = QHBoxLayout()
        for label, kind in (
            ("Export HTML report", "html"),
            ("Export JSON report", "json"),
            ("Export CSV differences", "csv"),
        ):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, selected=kind: self.export(selected))
            exports.addWidget(button)
        root.addLayout(exports)

    def _browse(self, target: QLineEdit):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select specification document", str(Path.home()),
            "Supported documents (*.pdf *.docx *.xlsx *.xml *.html *.htm *.txt *.md *.csv *.tsv *.json *.yaml *.yml);;All files (*)",
        )
        if path:
            target.setText(path)

    def compare(self):
        if not self.old_path.text().strip() or not self.new_path.text().strip():
            QMessageBox.information(
                self, "Select two documents",
                "Choose both a previous and a current specification version.",
            )
            return
        try:
            self.report = compare_specification_versions(
                self.old_path.text().strip(), self.new_path.text().strip()
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Comparison unavailable", str(exc))
            return
        summary = self.report["summary"]
        self.summary.setText(
            f"Comparison {self.report['comparison_id']} | "
            f"{summary['changed_sections']} changed sections | "
            f"{summary['added_hunks']} additions | "
            f"{summary['removed_hunks']} removals | "
            f"{summary['modified_hunks']} modifications | "
            f"Candidate criteria added: {len(summary['candidate_criteria_added'])}. "
            "Regulatory impact is not confirmed."
        )
        rows = self.report["section_changes"]
        self.sections.setRowCount(len(rows))
        for row, section in enumerate(rows):
            values = [
                section["section"], section["change_type"],
                str(section["old_line_count"]), str(section["new_line_count"]),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(256, row)
                self.sections.setItem(row, column, item)
        self.sections.resizeColumnsToContents()
        if rows:
            self.sections.selectRow(0)
        else:
            self.details.setPlainText("No textual differences were detected.")
        warnings = (
            self.report["old_document"]["warnings"]
            + self.report["new_document"]["warnings"]
        )
        if warnings:
            self.details.setPlainText("Extraction warnings:\n- " + "\n- ".join(warnings))

    def show_section(self):
        if not self.report:
            return
        selected = self.sections.selectionModel().selectedRows()
        if not selected:
            return
        section = self.report["section_changes"][selected[0].row()]
        blocks = []
        for hunk in section["hunks"]:
            blocks.append(
                f"--- {hunk['change_type'].upper()} ---\n"
                f"Previous lines {hunk['old_line_start']}–{hunk['old_line_end']}\n"
                + "\n".join(hunk["old_text"])
                + "\n\nCurrent lines "
                + f"{hunk['new_line_start']}–{hunk['new_line_end']}\n"
                + "\n".join(hunk["new_text"])
            )
        self.details.setPlainText("\n\n".join(blocks))

    def export(self, kind: str):
        if not self.report:
            QMessageBox.information(self, "No comparison", "Run a comparison before exporting.")
            return
        extensions = {"html": "html", "json": "json", "csv": "csv"}
        path, _ = QFileDialog.getSaveFileName(
            self, "Save comparison report",
            str(Path.home() / f"specification-comparison.{extensions[kind]}"),
            f"{kind.upper()} files (*.{extensions[kind]})",
        )
        if not path:
            return
        try:
            writers = {
                "html": write_comparison_html,
                "json": write_comparison_json,
                "csv": write_comparison_csv,
            }
            writers[kind](self.report, path)
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Report saved to:\n{path}")
