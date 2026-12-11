"""Desktop review workspace for candidate regulatory impact assessments."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .impact_review import (
    add_impact_evidence, default_impact_review_path, get_impact_review_audit,
    import_impact_assessment, load_impact_reviews, save_impact_reviews,
    summarize_impact_reviews, update_impact_review, REVIEW_STATUSES,
)


class ImpactProjectDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Register impact assessment")
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.project = QLineEdit()
        self.product = QLineEdit()
        self.application = QLineEdit()
        self.authority = QLineEdit()
        self.owner = QLineEdit()
        self.project.setPlaceholderText("Internal project or portfolio ID")
        self.product.setPlaceholderText("Product name")
        self.application.setPlaceholderText("e.g. NDA, MAA, ANDA number")
        self.authority.setPlaceholderText("e.g. FDA, EMA, Health Canada")
        self.owner.setPlaceholderText("Responsible reviewer or team")
        for label, widget in (
            ("Project ID", self.project), ("Product", self.product),
            ("Application", self.application), ("Authority", self.authority),
            ("Owner", self.owner),
        ):
            form.addRow(label, widget)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict[str, str]:
        return {
            "project_id": self.project.text().strip(),
            "product": self.product.text().strip(),
            "application": self.application.text().strip(),
            "authority": self.authority.text().strip(),
            "owner": self.owner.text().strip(),
        }


class ImpactReviewWorkspaceDialog(QDialog):
    def __init__(self, parent=None, assessment: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Regulatory Impact Review Workspace")
        self.resize(1180, 780)
        self.store_path = default_impact_review_path()
        self.store = load_impact_reviews(self.store_path)
        self.assessment = assessment
        self.current_review_id = None

        layout = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        actions = QHBoxLayout()
        import_button = QPushButton("Import current assessment")
        import_button.setEnabled(assessment is not None)
        import_button.clicked.connect(self._import_assessment)
        refresh_button = QPushButton("Refresh registry")
        refresh_button.clicked.connect(self._refresh)
        actions.addWidget(import_button)
        actions.addWidget(refresh_button)
        layout.addLayout(actions)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "Application", "Product", "Authority", "CTD module",
            "Candidate sections", "Status", "Owner", "Project",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._select_review)
        layout.addWidget(self.table, 2)

        detail = QHBoxLayout()
        left = QVBoxLayout()
        form = QFormLayout()
        self.status = QComboBox()
        self.status.addItems(sorted(REVIEW_STATUSES))
        self.owner = QLineEdit()
        self.reviewer = QLineEdit()
        self.rationale = QPlainTextEdit()
        self.rationale.setPlaceholderText(
            "Record the evidence-based reason for confirming, rejecting or deferring this candidate."
        )
        self.rationale.setMaximumHeight(105)
        form.addRow("Review status", self.status)
        form.addRow("Assigned owner", self.owner)
        form.addRow("Reviewer", self.reviewer)
        form.addRow("Decision rationale", self.rationale)
        left.addLayout(form)
        save_button = QPushButton("Save review decision")
        save_button.clicked.connect(self._save_review)
        left.addWidget(save_button)
        detail.addLayout(left, 2)

        right = QVBoxLayout()
        right.addWidget(QLabel("Candidate and evidence details"))
        self.evidence_view = QPlainTextEdit()
        self.evidence_view.setReadOnly(True)
        right.addWidget(self.evidence_view)
        evidence_button = QPushButton("Attach evidence file")
        evidence_button.clicked.connect(self._attach_evidence)
        right.addWidget(evidence_button)
        detail.addLayout(right, 3)
        layout.addLayout(detail, 2)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        self._refresh()

    def _refresh(self) -> None:
        self.store = load_impact_reviews(self.store_path)
        summary = summarize_impact_reviews(self.store)
        statuses = ", ".join(f"{key}: {value}" for key, value in summary["by_status"].items() if value)
        self.summary.setText(
            f"Review items: {summary['total']} | "
            + (statuses or "No decisions recorded yet.")
            + f" | Registry: {self.store_path}"
        )
        reviews = self.store.get("reviews", [])
        self.table.setRowCount(len(reviews))
        for row, item in enumerate(reviews):
            candidate = item.get("candidate_impact", {})
            values = [
                item.get("application", "Unspecified"),
                item.get("product", "Unspecified"),
                item.get("authority", "Unspecified"),
                candidate.get("module_id", "Unmapped"),
                ", ".join(candidate.get("candidate_sections", [])) or "Not identified",
                item.get("status", "Pending"),
                item.get("owner", ""),
                item.get("project_id", ""),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setData(256, item["review_id"])
                self.table.setItem(row, column, cell)
        self.current_review_id = None
        self.owner.clear()
        self.reviewer.clear()
        self.rationale.clear()
        self.evidence_view.clear()

    def _selected_item(self) -> dict | None:
        if not self.current_review_id:
            return None
        return next((item for item in self.store["reviews"]
                     if item["review_id"] == self.current_review_id), None)

    def _select_review(self) -> None:
        row = self.table.currentRow()
        if row < 0 or self.table.item(row, 0) is None:
            return
        review_id = self.table.item(row, 0).data(256)
        item = next((entry for entry in self.store["reviews"]
                     if entry["review_id"] == review_id), None)
        if item is None:
            return
        self.current_review_id = review_id
        self.status.setCurrentText(item.get("status", "Pending"))
        self.owner.setText(item.get("owner", ""))
        self.reviewer.setText(item.get("reviewer", ""))
        self.rationale.setPlainText(item.get("rationale", ""))
        detail = {
            "project": {key: item.get(key) for key in ("project_id", "product", "application", "authority")},
            "candidate_impact": item.get("candidate_impact"),
            "lifecycle_link": item.get("lifecycle_link"),
            "correlated_findings": item.get("correlated_findings"),
            "change_evidence": item.get("change_evidence"),
            "attached_evidence": item.get("evidence", []),
            "audit_history": get_impact_review_audit(self.store, review_id),
        }
        self.evidence_view.setPlainText(json.dumps(detail, indent=2, ensure_ascii=False))

    def _import_assessment(self) -> None:
        if self.assessment is None:
            return
        dialog = ImpactProjectDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.values()
        if not values["project_id"]:
            QMessageBox.information(self, "Project ID required", "Enter a project ID to register the assessment.")
            return
        try:
            self.store, created = import_impact_assessment(
                self.store, self.assessment, **values
            )
            save_impact_reviews(self.store, self.store_path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Import failed", str(exc))
            return
        self._refresh()
        QMessageBox.information(
            self, "Assessment imported",
            f"Added {len(created)} review item(s). Re-importing the same assessment will not create duplicates.",
        )

    def _save_review(self) -> None:
        if not self.current_review_id:
            QMessageBox.information(self, "Select a review item", "Choose a candidate impact first.")
            return
        try:
            updated = update_impact_review(
                self.store, self.current_review_id,
                status=self.status.currentText(),
                owner=self.owner.text(), reviewer=self.reviewer.text(),
                rationale=self.rationale.toPlainText(),
            )
            save_impact_reviews(updated, self.store_path)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Review not saved", str(exc))
            return
        self._refresh()
        QMessageBox.information(self, "Review saved", "The decision and audit event were saved.")

    def _attach_evidence(self) -> None:
        if not self.current_review_id:
            QMessageBox.information(self, "Select a review item", "Choose a candidate impact first.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Select review evidence")
        if not path:
            return
        title = Path(path).name
        try:
            updated = add_impact_evidence(
                self.store, self.current_review_id, title=title,
                file_path=path, added_by=self.reviewer.text() or self.owner.text(),
            )
            save_impact_reviews(updated, self.store_path)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.critical(self, "Evidence not attached", str(exc))
            return
        self._refresh()
        QMessageBox.information(
            self, "Evidence attached",
            "The registry stores the file path and SHA-256 fingerprint. The source file is not copied or modified.",
        )
