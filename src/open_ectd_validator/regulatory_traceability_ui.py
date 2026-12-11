"""Desktop workspace for regulatory change-to-submission traceability."""
from __future__ import annotations

from pathlib import Path
import json

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .regulatory_traceability import (
    build_traceability_matrix, link_change_to_submission, load_traceability_registry,
    new_traceability_registry, register_regulatory_change, save_traceability_registry,
    update_traceability_decision, record_implementation_evidence,
    update_implementation_status, write_traceability_html,
)


def default_traceability_path():
    return Path.home() / ".open-ectd-validator" / "traceability" / "registry.json"


class RegulatoryTraceabilityDialog(QDialog):
    def __init__(self, parent=None, registry_path=None):
        super().__init__(parent)
        self.setWindowTitle("Regulatory Change-to-Submission Traceability")
        self.resize(1320, 820)
        self.registry_path = Path(registry_path or default_traceability_path())
        self.registry = load_traceability_registry(self.registry_path)
        root = QVBoxLayout(self)
        intro = QLabel(
            "Connect source specification changes to products, applications, document versions, "
            "review decisions and implementation evidence. Links are explicit reviewer records."
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        actions = QHBoxLayout()
        import_button = QPushButton("Import specification comparison JSON")
        import_button.clicked.connect(self._import_comparison)
        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self._refresh)
        export_button = QPushButton("Export traceability HTML")
        export_button.clicked.connect(self._export)
        actions.addWidget(import_button)
        actions.addWidget(refresh_button)
        actions.addWidget(export_button)
        actions.addStretch(1)
        root.addLayout(actions)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        self.table = QTableWidget(0, 13)
        self.table.setHorizontalHeaderLabels([
            "Change ID", "Source", "Authority", "Project", "Product", "Application",
            "Document", "Old version", "New version", "Decision", "Implementation",
            "Owner", "Evidence",
        ])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        form = QFormLayout()
        self.change_picker = QComboBox()
        self.project = QLineEdit()
        self.product = QLineEdit()
        self.application = QLineEdit()
        self.authority = QLineEdit()
        self.document_id = QLineEdit()
        self.document_path = QLineEdit()
        self.old_version = QLineEdit()
        self.new_version = QLineEdit()
        self.sequence = QLineEdit()
        self.operation = QLineEdit()
        self.owner = QLineEdit()
        self.review_ids = QLineEdit()
        form.addRow("Regulatory change", self.change_picker)
        form.addRow("Project ID", self.project)
        form.addRow("Product", self.product)
        form.addRow("Application", self.application)
        form.addRow("Regulatory authority", self.authority)
        form.addRow("Document ID", self.document_id)
        form.addRow("Document path", self.document_path)
        form.addRow("Old document version", self.old_version)
        form.addRow("New document version", self.new_version)
        form.addRow("eCTD sequence", self.sequence)
        form.addRow("Lifecycle operation", self.operation)
        form.addRow("Owner", self.owner)
        form.addRow("Impact review IDs (comma separated)", self.review_ids)
        root.addWidget(QLabel("Link selected regulatory change to a submission"))
        root.addLayout(form)
        link_button = QPushButton("Create traceability link")
        link_button.clicked.connect(self._create_link)
        root.addWidget(link_button)
        review_actions = QHBoxLayout()
        decision_button = QPushButton("Record applicability decision")
        decision_button.clicked.connect(self._record_decision)
        evidence_button = QPushButton("Record implementation evidence")
        evidence_button.clicked.connect(self._record_evidence)
        status_button = QPushButton("Update implementation status")
        status_button.clicked.connect(self._update_status)
        review_actions.addWidget(decision_button)
        review_actions.addWidget(evidence_button)
        review_actions.addWidget(status_button)
        root.addLayout(review_actions)

        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        root.addWidget(close)
        self._render()

    def _persist(self):
        save_traceability_registry(self.registry, self.registry_path)

    def _refresh(self):
        self.registry = load_traceability_registry(self.registry_path)
        self._render()

    def _render(self):
        matrix = build_traceability_matrix(self.registry)
        self.summary.setText(
            f"Regulatory changes: {matrix['change_count']} · Submission/document links: "
            f"{matrix['submission_link_count']} · Applications: {matrix['linked_applications']} · "
            f"Implementation evidence records: {matrix['implementation_evidence_count']} · "
            f"Audit events: {matrix['audit_event_count']}\n"
            "Applicability and implementation states are reviewer-managed, not authority determinations."
        )
        self.matrix_rows = matrix["rows"]
        self.table.setRowCount(len(matrix["rows"]))
        for row, item in enumerate(matrix["rows"]):
            values = [
                item["change_id"], item["source_title"], item["authority"], item["project_id"],
                item["product"], item["application"], item["document_id"],
                item["old_document_version"], item["new_document_version"],
                item["decision"], item["implementation_status"], item["owner"],
                item["evidence_count"],
            ]
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value or "")))
        selected = self.change_picker.currentData()
        self.change_picker.blockSignals(True)
        self.change_picker.clear()
        for change in self.registry["changes"]:
            label = f"{change['change_id']} · {change['authority']} · {change['source_title']}"
            self.change_picker.addItem(label, change["change_id"])
        if selected:
            index = self.change_picker.findData(selected)
            if index >= 0:
                self.change_picker.setCurrentIndex(index)
        self.change_picker.blockSignals(False)

    def _import_comparison(self):
        source, _ = QFileDialog.getOpenFileName(
            self, "Select specification comparison JSON", "", "JSON reports (*.json)"
        )
        if not source:
            return
        try:
            comparison = json.loads(Path(source).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Import failed", str(exc))
            return
        authority, ok = self._prompt_text("Regulatory authority", "Enter authority (e.g. FDA, EMA):")
        if not ok or not authority.strip():
            return
        title, ok = self._prompt_text("Source title", "Enter the specification or guidance title:")
        if not ok or not title.strip():
            return
        old_version, ok = self._prompt_text("Old version", "Enter the previous source version:")
        if not ok:
            return
        new_version, ok = self._prompt_text("New version", "Enter the updated source version:")
        if not ok:
            return
        effective_date, ok = self._prompt_text(
            "Candidate effective date", "Optional candidate date (not verified until reviewed):"
        )
        if not ok:
            return
        source_reference, ok = self._prompt_text(
            "Official source reference", "Enter official URL or controlled source reference:"
        )
        if not ok:
            return
        try:
            self.registry, change_id, created = register_regulatory_change(
                self.registry, comparison, authority=authority, source_title=title,
                old_version=old_version, new_version=new_version,
                effective_date=effective_date, source_reference=source_reference,
            )
            self._persist()
            self._render()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.critical(self, "Registration failed", str(exc))
            return
        QMessageBox.information(
            self, "Regulatory change registered",
            f"{change_id} {'registered' if created else 'already exists'}."
        )

    def _prompt_text(self, title, label):
        from PySide6.QtWidgets import QInputDialog
        return QInputDialog.getText(self, title, label)

    def _create_link(self):
        change_id = self.change_picker.currentData()
        if not change_id:
            QMessageBox.information(self, "Select a change", "Import or select a regulatory change first.")
            return
        try:
            self.registry, link_id, created = link_change_to_submission(
                self.registry, change_id, project_id=self.project.text(),
                product=self.product.text(), application=self.application.text(),
                authority=self.authority.text(), document_id=self.document_id.text(),
                document_path=self.document_path.text(),
                old_document_version=self.old_version.text(),
                new_document_version=self.new_version.text(), sequence=self.sequence.text(),
                lifecycle_operation=self.operation.text(), owner=self.owner.text(),
                impact_review_ids=[value.strip() for value in self.review_ids.text().split(",") if value.strip()],
            )
            self._persist()
            self._render()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.critical(self, "Traceability link failed", str(exc))
            return
        QMessageBox.information(
            self, "Traceability link",
            f"{link_id} {'created' if created else 'already exists'}."
        )

    def _selected_link_id(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(getattr(self, "matrix_rows", [])):
            QMessageBox.information(self, "Select a traceability link", "Select a row in the traceability table first.")
            return None
        return self.matrix_rows[row]["link_id"]

    def _record_decision(self):
        link_id = self._selected_link_id()
        if not link_id:
            return
        from PySide6.QtWidgets import QInputDialog
        decision, ok = QInputDialog.getItem(self, "Applicability decision", "Decision:",
            ["Pending", "Applicable", "Not Applicable", "Needs Assessment"], 0, False)
        if not ok:
            return
        reviewer, ok = QInputDialog.getText(self, "Reviewer", "Reviewer name:")
        if not ok:
            return
        rationale, ok = QInputDialog.getMultiLineText(self, "Decision rationale", "Rationale:")
        if not ok:
            return
        try:
            self.registry = update_traceability_decision(
                self.registry, link_id, decision=decision, reviewer=reviewer, rationale=rationale)
            self._persist()
            self._render()
        except (ValueError, KeyError, OSError) as exc:
            QMessageBox.critical(self, "Decision not saved", str(exc))

    def _record_evidence(self):
        link_id = self._selected_link_id()
        if not link_id:
            return
        from PySide6.QtWidgets import QInputDialog
        evidence_type, ok = QInputDialog.getText(self, "Evidence type", "Evidence type:")
        if not ok:
            return
        reference, ok = QInputDialog.getText(self, "Evidence reference", "CI run, document ID or record reference:")
        if not ok:
            return
        description, ok = QInputDialog.getMultiLineText(self, "Evidence description", "Describe what this evidence demonstrates:")
        if not ok:
            return
        recorder, ok = QInputDialog.getText(self, "Recorder", "Recorded by:")
        if not ok:
            return
        outcome, ok = QInputDialog.getItem(self, "Evidence outcome", "Outcome:",
            ["Recorded", "Pass", "Fail", "Verified"], 0, False)
        if not ok:
            return
        file_path, _ = QFileDialog.getOpenFileName(self, "Optional evidence file")
        try:
            self.registry, _ = record_implementation_evidence(
                self.registry, link_id, evidence_type=evidence_type, reference=reference,
                description=description, recorded_by=recorder, outcome=outcome,
                file_path=file_path)
            self._persist()
            self._render()
        except (ValueError, KeyError, OSError) as exc:
            QMessageBox.critical(self, "Evidence not saved", str(exc))

    def _update_status(self):
        link_id = self._selected_link_id()
        if not link_id:
            return
        from PySide6.QtWidgets import QInputDialog
        status, ok = QInputDialog.getItem(self, "Implementation status", "Status:",
            ["Not Assessed", "Not Applicable", "Planned", "In Progress", "Implemented", "Verified"], 0, False)
        if not ok:
            return
        reviewer, ok = QInputDialog.getText(self, "Reviewer", "Reviewer name (required for Verified):")
        if not ok:
            return
        rationale, ok = QInputDialog.getMultiLineText(self, "Status rationale", "Verification rationale:")
        if not ok:
            return
        try:
            self.registry = update_implementation_status(
                self.registry, link_id, status=status, reviewer=reviewer, rationale=rationale)
            self._persist()
            self._render()
        except (ValueError, KeyError, OSError) as exc:
            QMessageBox.critical(self, "Status not saved", str(exc))

    def _export(self):
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export traceability report", "regulatory-change-traceability.html",
            "HTML report (*.html)",
        )
        if not destination:
            return
        try:
            write_traceability_html(build_traceability_matrix(self.registry), destination)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Saved report to:\n{destination}")
