"""Desktop workflow for recording and assessing regulatory specification changes."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from .change_impact import (
    CHANGE_TYPES, add_change_event, assess_and_store_change, create_change_event,
    default_change_register_path, load_change_register, save_change_register,
    update_change_status,
)
from .knowledge_base import load_knowledge_base
from .portfolio_registry import load_registry, materialize_projects


class RegulatoryChangeDialog(QDialog):
    """Local-first change register with transparent source-linked impact candidates."""

    def __init__(self, parent=None, register_path: str | Path | None = None,
                 profile_directory: str | Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Regulatory Change Impact Intelligence")
        self.resize(1100, 820)
        self.register_path = Path(register_path or default_change_register_path())
        self.profile_directory = Path(
            profile_directory or Path(__file__).resolve().parents[2] / "profiles"
        )
        self.knowledge_base = load_knowledge_base()
        self.register = load_change_register(self.register_path)
        try:
            self.portfolio_projects = materialize_projects(load_registry())
        except (OSError, ValueError, KeyError):
            self.portfolio_projects = []

        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Record a change from an official publication, then trace its source ID "
            "to candidate criteria, rules, terminology, CTD modules and profiles. "
            "This is a manual watchlist, not an automatic regulator-site monitor."
        ))

        form = QFormLayout()
        self.authority = QComboBox()
        self.authority.addItems(["FDA", "EMA / EU", "Health Canada", "TGA", "PMDA", "ICH", "Other"])
        self.source = QComboBox()
        for source_id, record in sorted(self.knowledge_base["sources"].items()):
            self.source.addItem(f"{source_id} | {record.get('title', '')}", source_id)
        self.source.currentIndexChanged.connect(self._source_changed)
        self.title = QLineEdit()
        self.change_type = QComboBox()
        self.change_type.addItems(sorted(CHANGE_TYPES))
        self.published_date = QLineEdit()
        self.published_date.setPlaceholderText("YYYY-MM-DD")
        self.effective_date = QLineEdit()
        self.effective_date.setPlaceholderText("YYYY-MM-DD")
        self.previous_version = QLineEdit()
        self.new_version = QLineEdit()
        self.affected_versions = QLineEdit()
        self.affected_versions.setPlaceholderText("Comma-separated, e.g. 3.2.2, EU M1 3.1.1")
        self.source_url = QLineEdit()
        self.summary = QPlainTextEdit()
        self.summary.setMaximumHeight(90)
        form.addRow("Authority / region", self.authority)
        form.addRow("Knowledge-base source", self.source)
        form.addRow("Change title", self.title)
        form.addRow("Change type", self.change_type)
        form.addRow("Publication date", self.published_date)
        form.addRow("Effective date", self.effective_date)
        form.addRow("Previous version", self.previous_version)
        form.addRow("New version", self.new_version)
        form.addRow("Affected versions (reviewer entered)", self.affected_versions)
        form.addRow("Official publication URL", self.source_url)
        form.addRow("Change summary", self.summary)
        root.addLayout(form)

        buttons = QHBoxLayout()
        self.save_button = QPushButton("Assess impact and save change")
        self.save_button.clicked.connect(self.save_change)
        self.open_source_button = QPushButton("Open selected official source")
        self.open_source_button.clicked.connect(self.open_source)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.open_source_button)
        root.addLayout(buttons)

        root.addWidget(QLabel("Recorded regulatory changes"))
        self.events_table = QTableWidget(0, 6)
        self.events_table.setHorizontalHeaderLabels(
            ["Published", "Authority", "Source ID", "Change", "Status", "Candidate rules"]
        )
        self.events_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.events_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.events_table.itemSelectionChanged.connect(self.show_selected_event)
        root.addWidget(self.events_table)

        review_form = QHBoxLayout()
        self.status = QComboBox()
        self.status.addItems([
            "New", "Under Review", "Impact Assessed", "Action Required",
            "Implemented", "Closed", "Not Applicable",
        ])
        self.reviewer = QLineEdit()
        self.reviewer.setPlaceholderText("Reviewer")
        self.review_note = QLineEdit()
        self.review_note.setPlaceholderText("Review note required for status change")
        self.update_status_button = QPushButton("Update selected event status")
        self.update_status_button.clicked.connect(self.update_selected_status)
        review_form.addWidget(self.status)
        review_form.addWidget(self.reviewer)
        review_form.addWidget(self.review_note)
        review_form.addWidget(self.update_status_button)
        root.addLayout(review_form)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Select a change to inspect its traceability and impact assessment.")
        root.addWidget(self.details)
        self._source_changed()
        self.refresh_events()

    def _source_changed(self, *_args):
        source_id = self.source.currentData()
        record = self.knowledge_base["sources"].get(source_id, {})
        self.source_url.setText(record.get("url", ""))

    def open_source(self):
        url = self.source_url.text().strip()
        if url.startswith(("https://", "http://")):
            QDesktopServices.openUrl(QUrl(url))
        else:
            QMessageBox.information(self, "Source URL missing", "Select a source with a published URL.")

    def save_change(self):
        source_id = self.source.currentData()
        source_record = self.knowledge_base["sources"].get(source_id, {})
        try:
            event = create_change_event(
                authority=self.authority.currentText(),
                source_id=source_id,
                title=self.title.text(),
                change_type=self.change_type.currentText(),
                summary=self.summary.toPlainText(),
                source_url=self.source_url.text(),
                published_date=self.published_date.text(),
                effective_date=self.effective_date.text(),
                previous_version=self.previous_version.text(),
                new_version=self.new_version.text(),
                affected_versions=[
                    value.strip() for value in self.affected_versions.text().split(",")
                    if value.strip()
                ],
            )
            event["source_title"] = source_record.get("title", "")
            add_change_event(self.register, event)
            assessment = assess_and_store_change(
                self.register, event["event_id"], self.knowledge_base,
                self.profile_directory, self.portfolio_projects
            )
            save_change_register(self.register, self.register_path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Change not saved", str(exc))
            return
        self.refresh_events(event["event_id"])
        self.details.setPlainText(json.dumps({
            "change_event": event,
            "impact_assessment": assessment,
        }, indent=2, ensure_ascii=False))
        QMessageBox.information(
            self, "Change recorded",
            "The change and source-linked candidate impact assessment were saved locally. "
            "A regulatory reviewer must confirm applicability and actions.",
        )

    def refresh_events(self, select_event_id=None):
        self.events_table.setRowCount(len(self.register["events"]))
        for row, event in enumerate(self.register["events"]):
            assessment = event.get("impact_assessment") or {}
            values = [
                event.get("published_date") or "Not supplied",
                event.get("authority", ""),
                event.get("source_id", ""),
                event.get("title", ""),
                event.get("status", ""),
                str(len(assessment.get("candidate_rule_impacts", []))),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setData(256, event.get("event_id"))
                self.events_table.setItem(row, column, cell)
            if event.get("event_id") == select_event_id:
                self.events_table.selectRow(row)
        self.events_table.resizeColumnsToContents()

    def _selected_event(self):
        rows = self.events_table.selectionModel().selectedRows()
        if not rows:
            return None
        cell = self.events_table.item(rows[0].row(), 0)
        event_id = cell.data(256) if cell else None
        return next((item for item in self.register["events"]
                     if item.get("event_id") == event_id), None)

    def show_selected_event(self):
        event = self._selected_event()
        if not event:
            return
        self.status.setCurrentText(event.get("status", "New"))
        self.details.setPlainText(json.dumps({
            "change_event": event,
            "impact_assessment": event.get("impact_assessment"),
        }, indent=2, ensure_ascii=False))

    def update_selected_status(self):
        event = self._selected_event()
        if not event:
            QMessageBox.information(self, "Select a change", "Select a recorded change first.")
            return
        try:
            update_change_status(
                self.register, event["event_id"], self.status.currentText(),
                self.reviewer.text(), self.review_note.text(),
            )
            save_change_register(self.register, self.register_path)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Status not updated", str(exc))
            return
        self.review_note.clear()
        self.refresh_events(event["event_id"])
        self.show_selected_event()
