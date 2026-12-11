"""Desktop workflow for comparing lifecycle-linked PDF document content."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from .content_intelligence import compare_pdf_documents, link_comparison_to_audit_trail
from .resolution import default_store_path, load_resolutions, save_resolutions
from .sequence_history import build_sequence_history


class DocumentContentIntelligenceDialog(QDialog):
    def __init__(self, submission_root: str | Path, parent=None) -> None:
        super().__init__(parent)
        self.submission_root = Path(submission_root).resolve()
        self.comparison = None
        self.setWindowTitle("Document Content Intelligence")
        self.resize(1000, 720)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.original_path = QLineEdit()
        self.replacement_path = QLineEdit()
        for field, label in ((self.original_path, "Original PDF"),
                              (self.replacement_path, "Replacement PDF")):
            browse = QPushButton("Browse…")
            browse.clicked.connect(lambda checked=False, target=field: self._browse(target))
            line = QHBoxLayout()
            line.addWidget(field)
            line.addWidget(browse)
            form.addRow(label, line)

        self.event_picker = QComboBox()
        self.event_picker.addItem("No lifecycle event link", None)
        try:
            history = build_sequence_history(self.submission_root, ectd_version="3.2.2")
            self.events = [
                event for event in history.get("events", [])
                if event.get("status") == "replaced"
            ]
            for event in self.events:
                label = (
                    f"{event.get('sequence')} | {event.get('document_id')} | "
                    f"{event.get('resolved_target')} → {event.get('href')}"
                )
                self.event_picker.addItem(label, event)
        except (OSError, ValueError):
            self.events = []
        form.addRow("Lifecycle replacement", self.event_picker)
        self.reviewer = QLineEdit()
        self.reviewer.setPlaceholderText("Required only when recording audit evidence")
        form.addRow("Reviewer", self.reviewer)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Optional reviewer note")
        form.addRow("Audit note", self.note)
        layout.addLayout(form)

        actions = QHBoxLayout()
        compare = QPushButton("Compare PDFs")
        compare.clicked.connect(self._compare)
        export = QPushButton("Export comparison JSON")
        export.clicked.connect(self._export)
        record = QPushButton("Record in lifecycle audit trail")
        record.clicked.connect(self._record)
        actions.addWidget(compare)
        actions.addWidget(export)
        actions.addWidget(record)
        layout.addLayout(actions)

        self.summary = QLabel("Choose an original and replacement PDF to begin.")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        tabs = QTabWidget()
        self.changes = QTableWidget(0, 4)
        self.changes.setHorizontalHeaderLabels(
            ["Change", "Original text", "Replacement text", "Line reference"]
        )
        self.changes.setWordWrap(True)
        self.changes.setAlternatingRowColors(True)
        self.changes.horizontalHeader().setStretchLastSection(True)
        tabs.addTab(self.changes, "Text changes")

        page_tab = QVBoxLayout()
        self.page_summary = QTableWidget(0, 4)
        self.page_summary.setHorizontalHeaderLabels(
            ["Page", "Status", "Original characters", "Replacement characters"]
        )
        self.page_summary.setAlternatingRowColors(True)
        page_tab.addWidget(self.page_summary)
        self.page_details = QTableWidget(0, 4)
        self.page_details.setHorizontalHeaderLabels(
            ["Page", "Original page text", "Replacement page text", "Detected changes"]
        )
        self.page_details.setWordWrap(True)
        self.page_details.setAlternatingRowColors(True)
        self.page_details.horizontalHeader().setStretchLastSection(True)
        page_tab.addWidget(self.page_details)
        page_widget = QWidget()
        page_widget.setLayout(page_tab)
        tabs.addTab(page_widget, "Page-by-page")

        self.table_changes = QTableWidget(0, 5)
        self.table_changes.setHorizontalHeaderLabels(
            ["Page", "Table", "Change", "Original rows", "Replacement rows / cell changes"]
        )
        self.table_changes.setWordWrap(True)
        self.table_changes.setAlternatingRowColors(True)
        self.table_changes.horizontalHeader().setStretchLastSection(True)
        tabs.addTab(self.table_changes, "Structured tables")

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Heading, metadata, lifecycle and extraction details appear here.")
        tabs.addTab(self.details, "Details and limitations")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def _browse(self, target: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select PDF document", str(self.submission_root),
            "PDF documents (*.pdf);;All files (*)",
        )
        if path:
            target.setText(path)

    def _compare(self) -> None:
        if not self.original_path.text().strip() or not self.replacement_path.text().strip():
            QMessageBox.information(self, "Select PDFs", "Choose both the original and replacement PDF.")
            return
        try:
            self.comparison = compare_pdf_documents(
                self.original_path.text().strip(),
                self.replacement_path.text().strip(),
                lifecycle_event=self.event_picker.currentData(),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(self, "Comparison failed", str(exc))
            return
        self.summary.setText(
            f"Status: {self.comparison['status']} | {self.comparison.get('document_summary', '')}"
        )
        rows = self.comparison.get("text_comparison", {}).get("changes", [])
        self.changes.setRowCount(len(rows))
        for row_index, item in enumerate(rows):
            old_lines = item.get("original_text", [])
            new_lines = item.get("replacement_text", [])
            line_ref = (
                f"Original {item.get('original_line_start') or '–'}–"
                f"{item.get('original_line_end') or '–'}; Replacement "
                f"{item.get('replacement_line_start') or '–'}–"
                f"{item.get('replacement_line_end') or '–'}"
            )
            values = [
                item["change_type"], "\n".join(old_lines),
                "\n".join(new_lines), line_ref,
            ]
            for column, value in enumerate(values):
                self.changes.setItem(row_index, column, QTableWidgetItem(value))
        page_rows = self.comparison.get("page_comparison", {}).get("pages", [])
        self.page_summary.setRowCount(len(page_rows))
        for row_index, item in enumerate(page_rows):
            values = [
                str(item["page"]), item["status"],
                str(item["original_character_count"]),
                str(item["replacement_character_count"]),
            ]
            for column, value in enumerate(values):
                self.page_summary.setItem(row_index, column, QTableWidgetItem(value))

        page_details = self.comparison.get("page_comparison", {}).get("page_details", [])
        self.page_details.setRowCount(len(page_details))
        for row_index, item in enumerate(page_details):
            detected = "\\n".join(
                f"{change['change_type']}: "
                f"{' | '.join(change.get('original_text', []))} => "
                f"{' | '.join(change.get('replacement_text', []))}"
                for change in item.get("changes", [])
            )
            values = [
                str(item["page"]), item.get("original_text", ""),
                item.get("replacement_text", ""), detected or item["status"],
            ]
            for column, value in enumerate(values):
                self.page_details.setItem(row_index, column, QTableWidgetItem(value))

        table_data = self.comparison.get("structured_table_comparison", {})
        table_rows = table_data.get("changes", [])
        self.table_changes.setRowCount(len(table_rows))
        for row_index, item in enumerate(table_rows):
            cell_changes = "; ".join(
                f"R{cell['row']}C{cell['column']}: {cell.get('original')!r} => {cell.get('replacement')!r}"
                for cell in item.get("cell_changes", [])
            )
            values = [
                str(item["page"]), str(item["table_index"]), item["change_type"],
                json.dumps(item.get("original_rows", []), ensure_ascii=False),
                json.dumps(item.get("replacement_rows", []), ensure_ascii=False)
                + (("\\n" + cell_changes) if cell_changes else ""),
            ]
            for column, value in enumerate(values):
                self.table_changes.setItem(row_index, column, QTableWidgetItem(value))

        detail = {
            "summary": self.comparison.get("summary"),
            "page_comparison_summary": self.comparison.get("page_comparison", {}).get("summary"),
            "structured_table_comparison": self.comparison.get("structured_table_comparison"),
            "heading_comparison": self.comparison.get("heading_comparison"),
            "table_comparison": self.comparison.get("table_comparison"),
            "metadata_changes": self.comparison.get("metadata_changes"),
            "lifecycle_link": self.comparison.get("lifecycle_link"),
            "limitations": self.comparison.get("limitations"),
        }
        self.details.setPlainText(json.dumps(detail, indent=2, ensure_ascii=False))

    def _export(self) -> None:
        if self.comparison is None:
            QMessageBox.information(self, "No comparison", "Run a comparison first.")
            return
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export document comparison", "document-content-comparison.json",
            "JSON report (*.json)",
        )
        if not destination:
            return
        try:
            Path(destination).write_text(
                json.dumps(self.comparison, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Comparison saved to:\n{destination}")

    def _record(self) -> None:
        if self.comparison is None:
            QMessageBox.information(self, "No comparison", "Run a comparison first.")
            return
        if not self.reviewer.text().strip():
            QMessageBox.information(self, "Reviewer required", "Enter the reviewer before recording audit evidence.")
            return
        try:
            path = default_store_path(self.submission_root)
            store = load_resolutions(path)
            updated = link_comparison_to_audit_trail(
                store, self.comparison, reviewer=self.reviewer.text(),
                note=self.note.text(),
            )
            save_resolutions(updated, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Audit record failed", str(exc))
            return
        QMessageBox.information(
            self, "Audit evidence recorded",
            f"Comparison {self.comparison['comparison_id']} was linked to the local reviewer sidecar audit trail. "
            "No finding was automatically resolved or accepted.",
        )
