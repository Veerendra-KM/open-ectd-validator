"""PySide6 interface for comparing local regulatory specification versions."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .change_impact import (
    CHANGE_TYPES, add_change_event, assess_and_store_change,
    create_change_event, default_change_register_path, load_change_register,
    save_change_register,
)
from .knowledge_base import load_knowledge_base
from .implementation_planning import build_implementation_plan
from .implementation_planning_ui import ImplementationPlanDialog
from .portfolio_registry import load_registry, materialize_projects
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
        self.current_event_id = None
        self.knowledge_base = load_knowledge_base()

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

        root.addWidget(QLabel("Candidate regulatory semantic classifications"))
        self.classifications = QTableWidget(0, 4)
        self.classifications.setHorizontalHeaderLabels(
            ["Candidate category", "Text change", "Evidence", "Candidate rule IDs"]
        )
        self.classifications.setSelectionBehavior(QTableWidget.SelectRows)
        self.classifications.setEditTriggers(QTableWidget.NoEditTriggers)
        root.addWidget(self.classifications)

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
        record_button = QPushButton("Record confirmed change in Regulatory Change Register")
        record_button.clicked.connect(self.record_as_change)
        root.addLayout(exports)
        root.addWidget(record_button)
        self.plan_button = QPushButton("Manage proposed rule implementation plan")
        self.plan_button.setEnabled(False)
        self.plan_button.clicked.connect(self.manage_implementation_plan)
        root.addWidget(self.plan_button)

    def _browse(self, target: QLineEdit):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select specification document", str(Path.home()),
            "Supported documents (*.pdf *.docx *.xlsx *.xml *.html *.htm *.txt *.md *.csv *.tsv *.json *.yaml *.yml);;All files (*)",
        )
        if path:
            target.setText(path)

    def compare(self):
        self.current_event_id = None
        self.plan_button.setEnabled(False)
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
        matches = self.report.get("knowledge_base_traceability", [])
        match_labels = [
            f"{item.get('criterion_id') or item.get('rule_id')}: {item.get('title', '')}"
            for item in matches
        ]
        match_text = "; ".join(match_labels) if match_labels else "No exact catalogue matches"
        self.summary.setText(
            f"Comparison {self.report['comparison_id']} | "
            f"{summary['changed_sections']} changed sections | "
            f"{summary['added_hunks']} additions | "
            f"{summary['removed_hunks']} removals | "
            f"{summary['modified_hunks']} modifications | "
            f"Candidate criteria added: {len(summary['candidate_criteria_added'])}. "
            f"Exact knowledge-base matches: {match_text}. "
            "Regulatory impact is not confirmed."
        )
        semantic = self.report.get("semantic_classification", {})
        classified = semantic.get("classifications", [])
        self.classifications.setRowCount(len(classified))
        for row, item in enumerate(classified):
            categories = item.get("classifications", [])
            category_text = "; ".join(value["category"] for value in categories)
            evidence_text = "; ".join(
                evidence for value in categories for evidence in value.get("evidence", [])
            ) or "No configured signal matched"
            values = [
                category_text,
                item.get("text_change_type", ""),
                evidence_text,
                ", ".join(item.get("candidate_rule_ids", [])),
            ]
            for column, value in enumerate(values):
                self.classifications.setItem(row, column, QTableWidgetItem(value))
        self.classifications.resizeColumnsToContents()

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

    def record_as_change(self):
        if not self.report:
            QMessageBox.information(self, "No comparison", "Run a comparison first.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Record specification change")
        dialog.resize(650, 520)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        authority = QComboBox()
        authority.addItems(["FDA", "EMA / EU", "Health Canada", "TGA", "PMDA", "ICH", "Other"])
        source = QComboBox()
        for source_id, record in sorted(self.knowledge_base["sources"].items()):
            source.addItem(f"{source_id} | {record.get('title', '')}", source_id)
        title = QLineEdit(
            f"Specification update: {self.report['old_document']['filename']} "
            f"to {self.report['new_document']['filename']}"
        )
        change_type = QComboBox()
        change_type.addItems(sorted(CHANGE_TYPES))
        published = QLineEdit()
        published.setPlaceholderText("YYYY-MM-DD, optional")
        effective = QLineEdit()
        effective.setPlaceholderText("YYYY-MM-DD, optional")
        previous_version = QLineEdit()
        new_version = QLineEdit()
        summary = QPlainTextEdit()
        summary.setPlainText(
            "Automated text comparison summary (reviewer confirmation required):\n"
            + json.dumps(self.report["summary"], indent=2, ensure_ascii=False)
        )
        summary.setMinimumHeight(150)
        form.addRow("Authority / region", authority)
        form.addRow("Linked knowledge-base source", source)
        form.addRow("Change title", title)
        form.addRow("Change type", change_type)
        form.addRow("Publication date", published)
        form.addRow("Effective date", effective)
        form.addRow("Previous version", previous_version)
        form.addRow("New version", new_version)
        form.addRow("Comparison summary", summary)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        source_id = source.currentData()
        source_record = self.knowledge_base["sources"].get(source_id, {})
        try:
            event = create_change_event(
                authority=authority.currentText(),
                source_id=source_id,
                title=title.text(),
                change_type=change_type.currentText(),
                summary=summary.toPlainText(),
                source_url=source_record.get("url", ""),
                published_date=published.text(),
                effective_date=effective.text(),
                previous_version=previous_version.text(),
                new_version=new_version.text(),
                affected_versions=[
                    value for value in (previous_version.text(), new_version.text())
                    if value.strip()
                ],
            )
            event["comparison_reference"] = {
                "comparison_id": self.report["comparison_id"],
                "old_document": self.report["old_document"],
                "new_document": self.report["new_document"],
                "summary": self.report["summary"],
                "knowledge_base_traceability": self.report.get("knowledge_base_traceability", []),
                "semantic_classification": self.report.get("semantic_classification", {}),
            }
            register_path = default_change_register_path()
            register = load_change_register(register_path)
            add_change_event(register, event)
            try:
                projects = materialize_projects(load_registry())
            except (OSError, ValueError, KeyError):
                projects = []
            profile_directory = Path(__file__).resolve().parents[2] / "profiles"
            assessment = assess_and_store_change(
                register, event["event_id"], self.knowledge_base,
                profile_directory, projects,
            )
            event["implementation_plan"] = build_implementation_plan(
                event["comparison_reference"], assessment
            )
            save_change_register(register, register_path)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Change not recorded", str(exc))
            return
        self.current_event_id = event["event_id"]
        self.plan_button.setEnabled(True)
        QMessageBox.information(
            self, "Change recorded",
            f"The comparison, source-linked candidate impact and {len(event['implementation_plan']['tasks'])} "
            "proposed implementation tasks have been saved to the local Regulatory Change Register. "
            "Reviewers must confirm applicability, assign owners and record regression evidence.",
        )

    def manage_implementation_plan(self):
        if not self.current_event_id:
            QMessageBox.information(
                self, "No recorded change",
                "Record the current comparison in the Regulatory Change Register first.",
            )
            return
        try:
            dialog = ImplementationPlanDialog(
                self.current_event_id, default_change_register_path(), self
            )
            dialog.exec()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Implementation plan unavailable", str(exc))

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
