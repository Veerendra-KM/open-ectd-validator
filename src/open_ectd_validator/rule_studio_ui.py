"""Desktop workspace for controlled regulatory rule drafting and review."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from .profiles import load_profile
from .rule_studio import (
    compare_rule_draft, create_rule_draft, decide_rule_review,
    empty_studio, export_approved_profile_patch, load_studio,
    record_studio_regression, save_studio, submit_rule_for_review,
    update_rule_draft,
)


class RuleChangeStudioDialog(QDialog):
    def __init__(self, parent=None, studio_path: str | Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Regulatory Rule Change Development Studio")
        self.resize(1120, 850)
        self.studio_path = Path(studio_path) if studio_path else None
        self.studio = load_studio(self.studio_path)
        self.current_id = None
        self.profile_dir = Path(__file__).resolve().parents[2] / "profiles"

        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Draft and review proposed rule metadata. Drafts remain outside active profiles. "
            "The linked Regression Laboratory executes allow-listed predicates against local fixtures. "
            "Rule approval and release approval are separate gates before profile changes."
        ))
        self.drafts = QTableWidget(0, 5)
        self.drafts.setHorizontalHeaderLabels(["Rule ID", "Profile", "Title", "Version", "Status"])
        self.drafts.setSelectionBehavior(QTableWidget.SelectRows)
        self.drafts.setEditTriggers(QTableWidget.NoEditTriggers)
        self.drafts.itemSelectionChanged.connect(self._select)
        root.addWidget(self.drafts)

        form = QFormLayout()
        self.profile = QComboBox()
        for path in sorted(self.profile_dir.glob("*.yaml")):
            try:
                loaded = load_profile(path)
                self.profile.addItem(
                    f"{loaded.authority} | {loaded.ectd_version} | {loaded.profile_id}",
                    {"profile_path": path.name, "profile_id": loaded.profile_id,
                     "authority": loaded.authority, "ectd_version": loaded.ectd_version},
                )
            except ValueError:
                continue
        self.rule_id = QLineEdit()
        self.title = QLineEdit()
        self.description = QPlainTextEdit()
        self.description.setMaximumHeight(90)
        self.status = QComboBox()
        self.status.addItems(["planned", "not_implemented", "implemented_generic",
                              "implemented_independent_precheck", "reference_only"])
        self.severity = QComboBox()
        self.severity.addItems(["ERROR", "WARNING", "INFO"])
        self.criterion = QComboBox()
        self.criterion.addItems(["Yes", "No"])
        self.source_ids = QLineEdit()
        self.source_ids.setPlaceholderText("Comma-separated IDs from the selected profile")
        self.proposed_source_id = QLineEdit()
        self.proposed_source_title = QLineEdit()
        self.proposed_source_version = QLineEdit()
        self.proposed_source_url = QLineEdit()
        self.rationale = QPlainTextEdit()
        self.rationale.setMaximumHeight(75)
        self.executable_rule = QPlainTextEdit()
        self.executable_rule.setMaximumHeight(115)
        self.executable_rule.setPlaceholderText("Optional JSON declarative rule. Only allow-listed predicates are supported.")
        self.author = QLineEdit()
        form.addRow("Target profile", self.profile)
        form.addRow("Rule ID", self.rule_id)
        form.addRow("Title", self.title)
        form.addRow("Description", self.description)
        form.addRow("Proposed status", self.status)
        form.addRow("Severity", self.severity)
        form.addRow("Regulatory criterion", self.criterion)
        form.addRow("Source IDs", self.source_ids)
        form.addRow("Optional new source ID", self.proposed_source_id)
        form.addRow("New source title", self.proposed_source_title)
        form.addRow("New source version", self.proposed_source_version)
        form.addRow("New source URL", self.proposed_source_url)
        form.addRow("Rationale", self.rationale)
        form.addRow("Executable rule JSON", self.executable_rule)
        form.addRow("Author", self.author)
        root.addLayout(form)

        buttons = QHBoxLayout()
        for label, callback in (
            ("New draft", self.new_draft), ("Save new version", self.save_draft),
            ("Compare with active rule", self.compare),
            ("Record regression Pass/Fail", self.record_regression),
            ("Submit for review", self.submit_review),
            ("Approve / reject", self.review),
            ("Export approved patch", self.export_patch),
            ("Open regression laboratory", self.open_regression_lab),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        root.addLayout(buttons)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(155)
        root.addWidget(self.details)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        root.addWidget(close)
        self._refresh()

    def _selected_profile(self):
        return self.profile.currentData() or {}

    def _select(self):
        rows = self.drafts.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        self.current_id = self.drafts.item(row, 0).data(256)
        item = next(x for x in self.studio["drafts"] if x["draft_id"] == self.current_id)
        idx = self.profile.findData({"profile_path": item["profile_path"], "profile_id": item["profile_id"],
                                     "authority": item["authority"], "ectd_version": item["ectd_version"]})
        if idx >= 0:
            self.profile.setCurrentIndex(idx)
        self.rule_id.setText(item["rule_id"])
        self.title.setText(item["title"])
        self.description.setPlainText(item["description"])
        self.status.setCurrentText(item["status"])
        self.severity.setCurrentText(item["severity"])
        self.criterion.setCurrentText("Yes" if item["regulatory_criterion"] else "No")
        self.source_ids.setText(", ".join(item["source_ids"]))
        self.rationale.setPlainText(item["rationale"])
        self.executable_rule.setPlainText(json.dumps(item.get("executable_rule") or {}, indent=2) if item.get("executable_rule") else "")
        proposed = item.get("proposed_sources", {})
        source_id = next(iter(proposed), "")
        source = proposed.get(source_id, {}) if source_id else {}
        self.proposed_source_id.setText(source_id)
        self.proposed_source_title.setText(source.get("title", ""))
        self.proposed_source_version.setText(source.get("version", ""))
        self.proposed_source_url.setText(source.get("url", ""))
        self.author.setText(item["author"])
        self.details.setPlainText(
            f"Draft: {item['draft_id']} | version {item['version']} | {item['draft_status']}\n"
            f"History entries: {len(item.get('history', []))} | Regression records: {len(item.get('regression_runs', []))}\n"
            f"Approval: {item.get('approval') or 'Pending'}"
        )

    def _refresh(self):
        self.drafts.setRowCount(len(self.studio["drafts"]))
        for row, item in enumerate(self.studio["drafts"]):
            values = [item["rule_id"], item["profile_id"], item["title"],
                      str(item["version"]), item["draft_status"]]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if col == 0:
                    cell.setData(256, item["draft_id"])
                self.drafts.setItem(row, col, cell)
        self.drafts.resizeColumnsToContents()

    def new_draft(self):
        self.current_id = None
        self.rule_id.clear()
        self.title.clear()
        self.description.clear()
        self.rationale.clear()
        self.executable_rule.clear()
        self.source_ids.clear()
        self.author.clear()
        self.proposed_source_id.clear()
        self.proposed_source_title.clear()
        self.proposed_source_version.clear()
        self.proposed_source_url.clear()
        self.details.setPlainText("New draft. Select a target profile and complete the required fields.")

    def _payload(self):
        meta = self._selected_profile()
        if not meta:
            raise ValueError("Select a target profile.")
        source_ids = [x.strip() for x in self.source_ids.text().split(",") if x.strip()]
        new_id = self.proposed_source_id.text().strip()
        proposed = {}
        if new_id:
            proposed[new_id] = {
                "title": self.proposed_source_title.text().strip(),
                "version": self.proposed_source_version.text().strip(),
                "url": self.proposed_source_url.text().strip(),
            }
            if new_id not in source_ids:
                source_ids.append(new_id)
        executable_text = self.executable_rule.toPlainText().strip()
        executable_rule = json.loads(executable_text) if executable_text else None
        return {
            **meta, "rule_id": self.rule_id.text().strip(),
            "title": self.title.text().strip(),
            "description": self.description.toPlainText().strip(),
            "status": self.status.currentText(),
            "severity": self.severity.currentText(),
            "regulatory_criterion": self.criterion.currentText() == "Yes",
            "source_ids": source_ids, "proposed_sources": proposed,
            "rationale": self.rationale.toPlainText().strip(),
            "executable_rule": executable_rule,
            "author": self.author.text().strip(),
        }

    def _persist(self):
        save_studio(self.studio, self.studio_path)
        self._refresh()

    def save_draft(self):
        try:
            payload = self._payload()
            if self.current_id:
                update_rule_draft(self.studio, self.current_id, payload,
                                  payload["author"], self.profile_dir)
            else:
                item = create_rule_draft(self.studio, payload, self.profile_dir)
                self.current_id = item["draft_id"]
            self._persist()
            self.details.setPlainText("Draft saved. Active validation profiles were not changed.")
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Draft not saved", str(exc))

    def compare(self):
        try:
            if not self.current_id:
                self.save_draft()
            item = next(x for x in self.studio["drafts"] if x["draft_id"] == self.current_id)
            self.details.setPlainText(__import__("json").dumps(
                compare_rule_draft(item, self.profile_dir), indent=2
            ))
        except (ValueError, KeyError, OSError) as exc:
            QMessageBox.warning(self, "Comparison unavailable", str(exc))

    def record_regression(self):
        if not self.current_id:
            QMessageBox.information(self, "Save draft first", "Save a draft before recording regression evidence.")
            return
        from PySide6.QtWidgets import QInputDialog
        outcome, ok = QInputDialog.getItem(self, "Regression result", "Recorded outcome:",
                                           ["Pass", "Fail"], 0, False)
        if not ok:
            return
        reference, ok = QInputDialog.getText(self, "Regression run", "CI / test run reference:")
        if not ok:
            return
        recorder, ok = QInputDialog.getText(self, "Regression recorder", "Recorded by:")
        if not ok:
            return
        try:
            record_studio_regression(self.studio, self.current_id, outcome=outcome,
                                     run_reference=reference, recorded_by=recorder)
            self._persist()
        except ValueError as exc:
            QMessageBox.warning(self, "Regression record rejected", str(exc))

    def submit_review(self):
        if not self.current_id:
            return
        try:
            submit_rule_for_review(self.studio, self.current_id, self.author.text())
            self._persist()
        except ValueError as exc:
            QMessageBox.warning(self, "Review submission blocked", str(exc))

    def review(self):
        if not self.current_id:
            return
        from PySide6.QtWidgets import QInputDialog
        decision, ok = QInputDialog.getItem(self, "Rule review", "Decision:",
                                            ["Approved", "Rejected"], 0, False)
        if not ok:
            return
        reviewer, ok = QInputDialog.getText(self, "Independent reviewer", "Reviewer:")
        if not ok:
            return
        note, ok = QInputDialog.getText(self, "Review note", "Decision rationale:")
        if not ok:
            return
        try:
            decide_rule_review(self.studio, self.current_id, decision=decision,
                               reviewer=reviewer, note=note)
            self._persist()
        except ValueError as exc:
            QMessageBox.warning(self, "Review decision blocked", str(exc))

    def open_regression_lab(self):
        if not self.current_id:
            QMessageBox.information(self, "Save draft first", "Save a rule draft before opening the regression laboratory.")
            return
        item = next(x for x in self.studio["drafts"] if x["draft_id"] == self.current_id)
        if not item.get("executable_rule"):
            QMessageBox.warning(self, "Executable rule required",
                                "Add and save a valid declarative executable rule before running fixtures.")
            return
        from .regression_lab_ui import RegressionLaboratoryDialog
        dialog = RegressionLaboratoryDialog(item, self, profile_directory=self.profile_dir)
        dialog.exec()

    def export_patch(self):
        if not self.current_id:
            return
        from PySide6.QtWidgets import QFileDialog
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export approved rule patch", "approved-rule-patch.yaml",
            "YAML patch (*.yaml *.yml)",
        )
        if not destination:
            return
        try:
            item = next(x for x in self.studio["drafts"] if x["draft_id"] == self.current_id)
            export_approved_profile_patch(item, destination)
            QMessageBox.information(self, "Patch exported",
                                    "Approved patch exported. Active profiles remain unchanged.")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Patch export blocked", str(exc))
