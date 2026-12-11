"""Desktop portfolio dashboard for reviewer-managed impact decisions."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from .impact_portfolio import (
    build_impact_portfolio_metrics, filter_impact_reviews,
    write_impact_portfolio_html,
)
from .impact_review import default_impact_review_path, load_impact_reviews


class RegulatoryImpactPortfolioDialog(QDialog):
    def __init__(self, parent=None, store=None, store_path=None):
        super().__init__(parent)
        self.setWindowTitle("Regulatory Impact Portfolio Dashboard")
        self.resize(1260, 820)
        self.store_path = store_path or default_impact_review_path()
        self.store = store if store is not None else load_impact_reviews(self.store_path)
        root = QVBoxLayout(self)

        self.kpis = QLabel()
        self.kpis.setWordWrap(True)
        root.addWidget(self.kpis)
        self.distribution = QLabel()
        self.distribution.setWordWrap(True)
        root.addWidget(self.distribution)
        self.activity = QLabel()
        self.activity.setWordWrap(True)
        root.addWidget(self.activity)

        filters = QHBoxLayout()
        self.project_filter = QComboBox()
        self.authority_filter = QComboBox()
        self.status_filter = QComboBox()
        self.owner_filter = QComboBox()
        for label, widget in (
            ("Project", self.project_filter), ("Authority", self.authority_filter),
            ("Status", self.status_filter), ("Owner", self.owner_filter),
        ):
            filters.addWidget(QLabel(label))
            filters.addWidget(widget)
            widget.currentIndexChanged.connect(self._render)
        root.addLayout(filters)

        self.application_table = QTableWidget(0, 8)
        self.application_table.setHorizontalHeaderLabels([
            "Project", "Product", "Application", "Authority", "Reviews",
            "Active", "Overdue", "Status distribution",
        ])
        self.application_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.application_table.setAlternatingRowColors(True)
        self.application_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.application_table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(QLabel("Application portfolio"))
        root.addWidget(self.application_table, 1)

        self.review_table = QTableWidget(0, 9)
        self.review_table.setHorizontalHeaderLabels([
            "Application", "Product", "Authority", "Module", "Sections",
            "Status", "Owner", "Reviewer", "Updated",
        ])
        self.review_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.review_table.setAlternatingRowColors(True)
        self.review_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.review_table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(QLabel("Impact review register"))
        root.addWidget(self.review_table, 2)

        actions = QHBoxLayout()
        refresh = QPushButton("Refresh registry")
        refresh.clicked.connect(self._refresh)
        export = QPushButton("Export filtered portfolio HTML")
        export.clicked.connect(self._export)
        actions.addWidget(refresh)
        actions.addWidget(export)
        actions.addStretch(1)
        root.addLayout(actions)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        root.addWidget(close)
        self._refresh()

    def _set_options(self, widget, values, first):
        current = widget.currentText()
        widget.blockSignals(True)
        widget.clear()
        widget.addItem(first)
        for value in sorted(values):
            if value and value != first:
                widget.addItem(str(value))
        if current:
            index = widget.findText(current)
            if index >= 0:
                widget.setCurrentIndex(index)
        widget.blockSignals(False)

    def _refresh(self):
        self.store = load_impact_reviews(self.store_path)
        reviews = self.store.get("reviews", [])
        self._set_options(self.project_filter,
                          {item.get("project_id", "Unassigned") for item in reviews},
                          "All projects")
        self._set_options(self.authority_filter,
                          {item.get("authority", "Unspecified") for item in reviews},
                          "All authorities")
        self._set_options(self.status_filter,
                          {item.get("status", "Unknown") for item in reviews},
                          "All statuses")
        self._set_options(self.owner_filter,
                          {(item.get("owner") or "").strip() or "Unassigned" for item in reviews},
                          "All owners")
        self._render()

    def _filtered(self):
        return filter_impact_reviews(
            self.store,
            project_id=self.project_filter.currentText(),
            authority=self.authority_filter.currentText(),
            status=self.status_filter.currentText(),
            owner=self.owner_filter.currentText(),
        )

    def _render(self):
        if not hasattr(self, "kpis"):
            return
        filtered = self._filtered()
        metrics = build_impact_portfolio_metrics({"reviews": filtered, "audit_events": self.store.get("audit_events", [])})
        statuses = " · ".join(f"{key}: {value}" for key, value in sorted(metrics["by_status"].items()))
        self.kpis.setText(
            f"Review items: {metrics['total_reviews']}    "
            f"Active: {metrics['active_reviews']}    "
            f"Confirmed: {metrics['confirmed']}    "
            f"Rejected: {metrics['rejected']}    "
            f"Overdue by age threshold: {metrics['overdue_count']}    "
            f"Audit events: {metrics['audit_event_count']}\n{statuses or 'No review records match these filters.'}"
        )
        self.application_table.setRowCount(len(metrics["applications"]))
        for row, item in enumerate(metrics["applications"]):
            active = sum(value for status, value in item["by_status"].items()
                         if status in {"Pending", "In Review", "Deferred", "Needs More Information"})
            values = [
                item["project_id"], item["product"], item["application"], item["authority"],
                item["total"], active, item["overdue"],
                ", ".join(f"{key}: {value}" for key, value in sorted(item["by_status"].items())),
            ]
            for col, value in enumerate(values):
                self.application_table.setItem(row, col, QTableWidgetItem(str(value)))
        module_text = " · ".join(f"{key}: {value}" for key, value in metrics["module_distribution"].items())
        owner_text = " · ".join(f"{key}: {value}" for key, value in metrics["owner_workload"].items())
        self.distribution.setText(
            f"CTD module distribution: {module_text or 'No data'}\\n"
            f"Reviewer workload: {owner_text or 'No data'}"
        )
        review_names = {item.get("review_id"): item for item in self.store.get("reviews", [])}
        events = sorted(
            self.store.get("audit_events", []),
            key=lambda event: str(event.get("occurred_at") or ""), reverse=True,
        )[:8]
        activity_lines = []
        for event in events:
            record = review_names.get(event.get("review_id"), {})
            changes = event.get("changes", {})
            decision = next((value.get("new") for value in changes.values()
                             if value.get("new") in {"Confirmed", "Rejected", "Pending", "In Review", "Deferred", "Needs More Information"}), "")
            activity_lines.append(
                f"{event.get('occurred_at', '')} · {record.get('application', 'Unknown application')} · "
                f"{event.get('actor', 'Unspecified')} · {event.get('event_type', 'event')} "
                f"{('· ' + decision) if decision else ''}"
            )
        self.activity.setText("Recent review activity: " + (" | ".join(activity_lines) if activity_lines else "No audit events recorded."))
        self.review_table.setRowCount(len(filtered))
        for row, item in enumerate(filtered):
            candidate = item.get("candidate_impact") or {}
            values = [
                item.get("application"), item.get("product"), item.get("authority"),
                candidate.get("module_id", "Unmapped"),
                ", ".join(candidate.get("candidate_sections", [])) or "Not identified",
                item.get("status"), item.get("owner") or "Unassigned",
                item.get("reviewer"), item.get("updated_at") or item.get("created_at"),
            ]
            for col, value in enumerate(values):
                self.review_table.setItem(row, col, QTableWidgetItem(str(value or "")))

    def _export(self):
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export impact portfolio", "regulatory-impact-portfolio.html",
            "HTML report (*.html)",
        )
        if not destination:
            return
        try:
            filtered = self._filtered()
            metrics = build_impact_portfolio_metrics({
                "reviews": filtered, "audit_events": self.store.get("audit_events", [])
            })
            write_impact_portfolio_html(metrics, filtered, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Portfolio export failed", str(exc))
            return
        QMessageBox.information(self, "Portfolio exported", f"Saved report to:\n{destination}")
