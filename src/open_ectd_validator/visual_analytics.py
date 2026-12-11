"""Interactive Qt Charts workspace for validation and publishing quality analytics."""

from collections import defaultdict
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush, QPainter
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
    QPlainTextEdit, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)
from PySide6.QtCharts import (
    QBarCategoryAxis, QBarSet, QBarSeries, QChart, QChartView,
    QLineSeries, QValueAxis,
)

from .dashboard import build_dashboard_metrics
from .management_export import write_management_csv, write_management_html
from .portfolio import write_portfolio_html
from .sequence_history_analytics import build_document_history_metrics


class _InteractiveChartView(QChartView):
    def mouseDoubleClickEvent(self, event):
        self.chart().zoomReset()
        super().mouseDoubleClickEvent(event)


def _chart_view(chart):
    chart.legend().setVisible(True)
    chart.legend().setAlignment(Qt.AlignBottom)
    view = _InteractiveChartView(chart)
    view.setRenderHint(QPainter.Antialiasing)
    view.setRubberBand(QChartView.RectangleRubberBand)
    view.setMinimumHeight(300)
    view.setToolTip("Drag to zoom into a region. Double-click to reset the chart view.")
    return view


def _line_chart(metrics, selected_sequence="All sequences"):
    chart = QChart()
    chart.setTitle("Finding trend across saved validation runs")
    chart.setAnimationOptions(QChart.SeriesAnimations)
    grouped = defaultdict(list)
    for row in metrics.get("sequence_trend", []):
        if selected_sequence != "All sequences" and row["sequence"] != selected_sequence:
            continue
        grouped[row["sequence"]].append(row)
    if not grouped:
        chart.setTitle("No sequence trend data yet. Run validation more than once.")
    max_run = max((int(row["run"]) for rows in grouped.values() for row in rows), default=1)
    max_count = max((int(row["count"]) for rows in grouped.values() for row in rows), default=1)
    for sequence, rows in sorted(grouped.items()):
        series = QLineSeries()
        series.setName(sequence)
        for row in sorted(rows, key=lambda item: item["run"]):
            series.append(float(row["run"]), float(row["count"]))
        series.hovered.connect(
            lambda point, state, seq=sequence, s=series:
            s.setName(f"{seq}: {point.y():g} findings (run {point.x():g})" if state else seq)
        )
        chart.addSeries(series)
    x_axis = QValueAxis()
    x_axis.setTitleText("Saved validation run")
    x_axis.setRange(1, max(2, max_run))
    x_axis.setTickCount(min(8, max(2, max_run)))
    y_axis = QValueAxis()
    y_axis.setTitleText("Finding count")
    y_axis.setRange(0, max(1, max_count * 1.15))
    y_axis.setLabelFormat("%d")
    chart.addAxis(x_axis, Qt.AlignBottom)
    chart.addAxis(y_axis, Qt.AlignLeft)
    for series in chart.series():
        series.attachAxis(x_axis)
        series.attachAxis(y_axis)
    return chart


def _module_chart(metrics):
    chart = QChart()
    chart.setTitle("Latest finding distribution by CTD module")
    values = metrics.get("by_module", [])
    if not values:
        chart.setTitle("No module assignments in the latest run")
        return chart
    bars = QBarSeries()
    bar_set = QBarSet("Findings")
    for item in values:
        bar_set.append(int(item["count"]))
    bars.append(bar_set)
    chart.addSeries(bars)
    categories = QBarCategoryAxis()
    categories.append([item["module"] for item in values])
    axis = QValueAxis()
    axis.setRange(0, max(1, max(int(x["count"]) for x in values) * 1.15))
    axis.setLabelFormat("%d")
    chart.addAxis(categories, Qt.AlignBottom)
    chart.addAxis(axis, Qt.AlignLeft)
    bars.attachAxis(categories)
    bars.attachAxis(axis)
    return chart


def _reviewer_chart(metrics):
    chart = QChart()
    chart.setTitle("Reviewer workload and completed decisions")
    values = metrics.get("reviewer_performance", [])
    if not values:
        chart.setTitle("Reviewer assignments will appear when findings are assigned")
        return chart
    series = QBarSeries()
    assigned, completed = QBarSet("Assigned"), QBarSet("Resolved / accepted")
    for item in values:
        assigned.append(int(item["assigned"]))
        completed.append(int(item["resolved"]))
    series.append(assigned)
    series.append(completed)
    chart.addSeries(series)
    categories = QBarCategoryAxis()
    categories.append([item["reviewer"] for item in values])
    axis = QValueAxis()
    axis.setRange(0, max(1, max(int(x["assigned"]) for x in values) * 1.15))
    axis.setLabelFormat("%d")
    chart.addAxis(categories, Qt.AlignBottom)
    chart.addAxis(axis, Qt.AlignLeft)
    series.attachAxis(categories)
    series.attachAxis(axis)
    return chart


def _status_chart(metrics):
    chart = QChart()
    chart.setTitle("Finding review status")
    values = metrics.get("review_status", {})
    bars = QBarSeries()
    bar_set = QBarSet("Findings")
    labels = ["Open", "In Review", "Resolved", "Accepted"]
    for label in labels:
        bar_set.append(int(values.get(label, 0)))
    bars.append(bar_set)
    chart.addSeries(bars)
    categories = QBarCategoryAxis()
    categories.append(labels)
    axis = QValueAxis()
    axis.setRange(0, max(1, max((int(values.get(x, 0)) for x in labels), default=0) * 1.15))
    axis.setLabelFormat("%d")
    chart.addAxis(categories, Qt.AlignBottom)
    chart.addAxis(axis, Qt.AlignLeft)
    bars.attachAxis(categories)
    bars.attachAxis(axis)
    return chart



def _rule_chart(metrics):
    chart = QChart()
    chart.setTitle("Most frequently triggered validation rules")
    values = metrics.get("top_rules", [])
    if not values:
        chart.setTitle("No triggered rules in the latest run")
        return chart
    bars = QBarSeries()
    bar_set = QBarSet("Findings")
    for item in values:
        bar_set.append(int(item["count"]))
    bars.append(bar_set)
    chart.addSeries(bars)
    categories = QBarCategoryAxis()
    categories.append([item["rule_id"] for item in values])
    axis = QValueAxis()
    axis.setRange(0, max(1, max(int(x["count"]) for x in values) * 1.15))
    axis.setLabelFormat("%d")
    chart.addAxis(categories, Qt.AlignBottom)
    chart.addAxis(axis, Qt.AlignLeft)
    bars.attachAxis(categories)
    bars.attachAxis(axis)
    return chart

def _lifecycle_timeline_chart(rows, selected_application="All applications"):
    chart = QChart()
    chart.setTitle("Finding counts by sequence across application snapshots")
    grouped = defaultdict(lambda: defaultdict(int))
    for row in rows:
        application = row.get("application") or "Unspecified"
        if selected_application != "All applications" and application != selected_application:
            continue
        for sequence_row in row.get("sequence_counts", []):
            grouped[(application, sequence_row["sequence"])][int(row["run"])] += int(sequence_row["count"])
    if not grouped:
        chart.setTitle("No sequence lifecycle data for this application yet")
        return chart
    max_run = max((run for values in grouped.values() for run in values), default=1)
    max_count = max((count for values in grouped.values() for count in values.values()), default=1)
    for (application, sequence), values in sorted(grouped.items()):
        series = QLineSeries()
        series.setName(f"{application} · {sequence}")
        for run, count in sorted(values.items()):
            series.append(float(run), float(count))
        chart.addSeries(series)
    x_axis, y_axis = QValueAxis(), QValueAxis()
    x_axis.setTitleText("Snapshot run")
    x_axis.setRange(1, max(2, max_run))
    y_axis.setTitleText("Finding count")
    y_axis.setRange(0, max(1, max_count * 1.15))
    y_axis.setLabelFormat("%d")
    chart.addAxis(x_axis, Qt.AlignBottom)
    chart.addAxis(y_axis, Qt.AlignLeft)
    for series in chart.series():
        series.attachAxis(x_axis)
        series.attachAxis(y_axis)
    return chart


def _application_comparison_chart(portfolio_metrics):
    chart = QChart()
    chart.setTitle("Application-level finding comparison")
    timelines = portfolio_metrics.get("sequence_lifecycle", [])
    lifecycle = portfolio_metrics.get("finding_lifecycle", [])
    latest_by_project = {}
    for row in timelines:
        app = row.get("application") or "Unspecified"
        project = row.get("project") or "Unassigned project"
        timestamp = str(row.get("generated_at") or "")
        key = (app, project)
        previous = latest_by_project.get(key)
        if previous is None or timestamp >= previous[0]:
            latest_by_project[key] = (timestamp, int(row.get("total_findings", 0)))
    latest_by_application = defaultdict(int)
    for (app, _project), (_timestamp, count) in latest_by_project.items():
        latest_by_application[app] += count
    recurring = defaultdict(int)
    for item in lifecycle:
        if item.get("state") == "Recurring across sequences":
            recurring[item.get("application") or "Unspecified"] += 1
    applications = sorted(set(latest_by_application) | set(recurring))
    if not applications:
        chart.setTitle("Application comparisons appear after snapshots are imported")
        return chart
    latest_set, recurring_set = QBarSet("Latest snapshot findings"), QBarSet("Recurring findings")
    for application in applications:
        latest_set.append(latest_by_application.get(application, 0))
        recurring_set.append(recurring.get(application, 0))
    series = QBarSeries()
    series.append(latest_set)
    series.append(recurring_set)
    chart.addSeries(series)
    categories = QBarCategoryAxis()
    categories.append(applications)
    axis = QValueAxis()
    axis.setRange(0, max(1, max(
        [latest_by_application.get(app, 0) for app in applications]
        + [recurring.get(app, 0) for app in applications]
    ) * 1.15))
    axis.setLabelFormat("%d")
    chart.addAxis(categories, Qt.AlignBottom)
    chart.addAxis(axis, Qt.AlignLeft)
    series.attachAxis(categories)
    series.attachAxis(axis)
    return chart


def _document_timeline_chart(events, document_id=""):
    chart = QChart()
    chart.setTitle(f"Document lifecycle timeline · {document_id}" if document_id
                   else "Select a document to inspect its lifecycle")
    if not events:
        chart.setTitle("No processed lifecycle events for this document")
        return chart
    operation_values = {"new": 1, "replace": 2, "append": 3, "delete": 4}
    grouped = defaultdict(list)
    for event in events:
        grouped[event.get("document_id") or "Unresolved document"].append(event)
    for logical_id, document_events in sorted(grouped.items()):
        series = QLineSeries()
        series.setName(str(logical_id))
        series.setPointsVisible(True)
        for event in document_events:
            y_value = operation_values.get(event.get("operation"), 0)
            series.append(float(event.get("step", 0)), float(y_value))
        chart.addSeries(series)
    x_axis, y_axis = QValueAxis(), QValueAxis()
    x_axis.setTitleText("Document event order")
    x_axis.setRange(0, max(2, len(events) + 1))
    x_axis.setLabelFormat("%d")
    y_axis.setTitleText("Operation code: 1 New · 2 Replace · 3 Append · 4 Delete")
    y_axis.setRange(0.5, 4.5)
    y_axis.setTickCount(5)
    y_axis.setLabelFormat("%d")
    chart.addAxis(x_axis, Qt.AlignBottom)
    chart.addAxis(y_axis, Qt.AlignLeft)
    series.attachAxis(x_axis)
    series.attachAxis(y_axis)
    return chart


def _replacement_chain_chart(chains):
    chart = QChart()
    chart.setTitle("Replacement events by logical document")
    if not chains:
        chart.setTitle("No replacement chains in the reconstructed history")
        return chart
    bars = QBarSeries()
    values = QBarSet("Replacement steps")
    for chain in chains:
        values.append(int(chain.get("replacement_count", 0)))
    bars.append(values)
    chart.addSeries(bars)
    categories = QBarCategoryAxis()
    categories.append([str(item.get("document_id", ""))[:22] for item in chains])
    axis = QValueAxis()
    axis.setRange(0, max(1, max(item.get("replacement_count", 0) for item in chains) * 1.15))
    axis.setLabelFormat("%d")
    chart.addAxis(categories, Qt.AlignBottom)
    chart.addAxis(axis, Qt.AlignLeft)
    bars.attachAxis(categories)
    bars.attachAxis(axis)
    return chart


class VisualAnalyticsDialog(QDialog):
    """Tabbed interactive charts, heatmap, reviewer analytics and management exports."""

    def __init__(self, reports, store, parent=None, portfolio_metrics=None, sequence_history_result=None):
        super().__init__(parent)
        self.setWindowTitle("Open eCTD Validator | Visual Analytics")
        self.resize(1180, 820)
        self.reports = reports
        self.store = store
        self.metrics = build_dashboard_metrics(reports, store)
        self.portfolio_metrics = portfolio_metrics
        self.document_history_metrics = (
            build_document_history_metrics(sequence_history_result)
            if sequence_history_result is not None else None
        )
        self.score_inputs = {"severity_weights": {}, "status_multipliers": {}}
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self._build_overview()
        self._build_heatmap()
        self._build_reviewers()
        self._build_rules()
        self._build_exports()
        if self.document_history_metrics is not None:
            self._build_document_history_workspace()
        if self.portfolio_metrics is not None:
            self._build_lifecycle_workspace()
            self._build_remediation_workspace()

        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        root.addWidget(close)

    def _build_overview(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        latest = self.metrics["latest"]
        score = self.metrics["quality_score"]
        layout.addWidget(QLabel(
            f"Runs: {self.metrics['run_count']}   |   Findings: {latest['total_findings']}   |   "
            f"Errors: {latest['errors']}   |   Warnings: {latest['warnings']}   |   "
            f"Information: {latest['information']}"
        ))
        form = QFormLayout()
        for group, values in score["configuration"].items():
            for key, value in values.items():
                control = QDoubleSpinBox()
                control.setRange(0, 100)
                control.setDecimals(2)
                control.setValue(float(value))
                self.score_inputs[group][key] = control
                form.addRow(f"{group.replace('_', ' ').title()} · {key}", control)
        layout.addLayout(form)
        score_label = QLabel()
        layout.addWidget(score_label)

        def refresh_score():
            config = {group: {key: control.value() for key, control in items.items()}
                      for group, items in self.score_inputs.items()}
            updated = build_dashboard_metrics(self.reports, self.store, config)["quality_score"]
            score_label.setText(
                f"Operational score: {updated['score']:.1f}/100 | Penalty: {updated['penalty']:.2f}\n"
                f"{updated['method']}\n{updated['disclaimer']}"
            )
        recalc = QPushButton("Recalculate score with selected weights")
        recalc.clicked.connect(refresh_score)
        layout.addWidget(recalc)
        refresh_score()

        selector = QComboBox()
        selector.addItem("All sequences")
        selector.addItems(sorted({row["sequence"] for row in self.metrics["sequence_trend"]}))
        layout.addWidget(QLabel("Filter sequence trend"))
        layout.addWidget(selector)
        trend_holder = QWidget()
        trend_layout = QVBoxLayout(trend_holder)
        trend_layout.setContentsMargins(0, 0, 0, 0)
        trend_layout.addWidget(_chart_view(_line_chart(self.metrics)))
        selector.currentTextChanged.connect(lambda value: self._replace_chart(trend_layout, _line_chart(self.metrics, value)))
        layout.addWidget(trend_holder)
        layout.addWidget(_chart_view(_module_chart(self.metrics)))
        layout.addWidget(_chart_view(_status_chart(self.metrics)))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Overview & trends")

    @staticmethod
    def _replace_chart(layout, chart):
        old = layout.takeAt(0)
        if old and old.widget():
            old.widget().deleteLater()
        layout.addWidget(_chart_view(chart))

    def _build_heatmap(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("Latest run · finding count by submission sequence and CTD module"))
        rows = self.metrics.get("module_heatmap", [])
        sequences = sorted({item["sequence"] for item in rows})
        modules = sorted({item["module"] for item in rows})
        table = QTableWidget(len(sequences), len(modules) + 1)
        table.setHorizontalHeaderLabels(["Sequence"] + modules)
        values = {(x["sequence"], x["module"]): int(x["count"]) for x in rows}
        maximum = max(values.values(), default=1)
        for row_index, sequence in enumerate(sequences):
            table.setItem(row_index, 0, QTableWidgetItem(sequence))
            for column_index, module in enumerate(modules, start=1):
                count = values.get((sequence, module), 0)
                item = QTableWidgetItem(str(count))
                intensity = count / maximum
                item.setBackground(QBrush(QColor(220 - int(90*intensity), 235 - int(80*intensity), 250 - int(55*intensity))))
                item.setTextAlignment(Qt.AlignCenter)
                item.setToolTip(f"Sequence {sequence} · {module} · {count} findings")
                table.setItem(row_index, column_index, item)
        table.resizeColumnsToContents()
        layout.addWidget(table)
        layout.addWidget(QLabel("Darker cells indicate more findings. Zero-count combinations are shown as 0."))
        self.tabs.addTab(page, "Module heatmap")

    def _build_reviewers(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(_chart_view(_reviewer_chart(self.metrics)))
        rows = self.metrics.get("reviewer_performance", [])
        columns = ["reviewer", "assigned", "resolved", "open", "resolution_rate_pct",
                   "avg_turnaround_hours", "median_turnaround_hours"]
        table = QTableWidget(len(rows), len(columns))
        table.setHorizontalHeaderLabels([x.replace("_", " ").title() for x in columns])
        for i, row in enumerate(rows):
            for j, column in enumerate(columns):
                value = row.get(column)
                if column.endswith("_hours") and value is None:
                    value = "n/a"
                elif column == "resolution_rate_pct":
                    value = f"{value:.1f}%"
                table.setItem(i, j, QTableWidgetItem(str(value if value is not None else "")))
        table.resizeColumnsToContents()
        layout.addWidget(table)
        layout.addWidget(QLabel(
            "Turnaround is measured from the first recorded reviewer entry to Resolved/Accepted. "
            "It is unavailable where timestamps are missing. Workload is not a productivity ranking."
        ))
        self.tabs.addTab(page, "Reviewer performance")

    def _build_rules(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(_chart_view(_rule_chart(self.metrics)))
        rows = self.metrics.get("top_rules", [])
        table = QTableWidget(len(rows), 2)
        table.setHorizontalHeaderLabels(["Rule ID", "Finding count"])
        for i, row in enumerate(rows):
            table.setItem(i, 0, QTableWidgetItem(row["rule_id"]))
            table.setItem(i, 1, QTableWidgetItem(str(row["count"])))
        table.resizeColumnsToContents()
        layout.addWidget(table)
        self.tabs.addTab(page, "Rule frequency")

    def _build_exports(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(
            "Export a self-contained management dashboard or a long-form CSV dataset. "
            "Exports include aggregate metrics only, not the original submission documents."
        ))
        html_button = QPushButton("Export interactive management dashboard (HTML)")
        csv_button = QPushButton("Export management analytics (CSV)")
        html_button.clicked.connect(self._export_html)
        csv_button.clicked.connect(self._export_csv)
        layout.addWidget(html_button)
        layout.addWidget(csv_button)
        layout.addWidget(QLabel(
            "HTML includes inline SVG charts, sequence/module heatmap, reviewer performance and methodology. "
            "The CSV contains trend, module, rule, review and reviewer-performance records."
        ))
        self.tabs.addTab(page, "Management exports")


    def _build_lifecycle_workspace(self):
        """Interactive application comparisons and sequence-aware finding filters."""
        portfolio = self.portfolio_metrics or {}
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(
            "Lifecycle intelligence is derived from imported report snapshots grouped by registered application. "
            "Finding correlation uses rule ID, sequence-normalized path and message."
        ))

        applications = sorted({
            row.get("application") or "Unspecified"
            for row in portfolio.get("sequence_lifecycle", [])
        } | {
            item.get("application") or "Unspecified"
            for item in portfolio.get("finding_lifecycle", [])
        })
        application_filter = QComboBox()
        application_filter.addItem("All applications")
        application_filter.addItems(applications)
        state_filter = QComboBox()
        state_filter.addItems([
            "All findings", "Recurring across sequences",
            "Persistent in latest snapshot", "Not reproduced in latest snapshot",
            "Observed once",
        ])
        self.lifecycle_application_filter = application_filter
        self.lifecycle_state_filter = state_filter
        layout.addWidget(QLabel("Compare / filter application"))
        layout.addWidget(application_filter)
        layout.addWidget(QLabel("Filter lifecycle state"))
        layout.addWidget(state_filter)

        comparison_view = _chart_view(_application_comparison_chart(portfolio))
        layout.addWidget(comparison_view)
        timeline_holder = QWidget()
        timeline_layout = QVBoxLayout(timeline_holder)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.addWidget(_chart_view(_lifecycle_timeline_chart(
            portfolio.get("sequence_lifecycle", [])
        )))
        layout.addWidget(timeline_holder)

        summary = portfolio.get("lifecycle_summary", {})
        summary_label = QLabel(
            f"Tracked finding identities: {summary.get('tracked_findings', 0)}  |  "
            f"Recurring across sequences: {summary.get('recurring_across_sequences', 0)}  |  "
            f"Persistent in latest snapshot: {summary.get('persistent_in_latest_snapshot', 0)}  |  "
            f"Not reproduced in latest snapshot: {summary.get('not_reproduced_in_latest_snapshot', 0)}"
        )
        layout.addWidget(summary_label)

        columns = [
            ("application", "Application"), ("project", "Project"),
            ("rule_id", "Rule ID"), ("canonical_path", "Canonical path"),
            ("observed_sequences", "Observed sequences"),
            ("snapshot_count", "Snapshots"), ("occurrence_count", "Occurrences"),
            ("state", "Lifecycle state"), ("first_seen", "First seen"),
            ("last_seen", "Last seen"), ("lifecycle_id", "Lifecycle ID"),
        ]
        table = QTableWidget(0, len(columns))
        self.lifecycle_table = table
        table.setHorizontalHeaderLabels([label for _, label in columns])
        table.setColumnHidden(len(columns) - 1, True)
        table.cellDoubleClicked.connect(self._show_lifecycle_detail)
        table.setSortingEnabled(True)
        layout.addWidget(table)
        layout.addWidget(QLabel("Double-click a finding row to inspect source report evidence and reviewer history."))

        def refresh():
            selected_app = application_filter.currentText()
            selected_state = state_filter.currentText()
            filtered = []
            for item in portfolio.get("finding_lifecycle", []):
                item_app = item.get("application") or "Unspecified"
                if selected_app != "All applications" and item_app != selected_app:
                    continue
                if selected_state != "All findings" and item.get("state") != selected_state:
                    continue
                filtered.append(item)
            table.setSortingEnabled(False)
            table.setRowCount(len(filtered))
            for row_index, item in enumerate(filtered):
                values = {
                    **item,
                    "application": item.get("application") or "Unspecified",
                    "observed_sequences": ", ".join(item.get("observed_sequences", [])),
                    "lifecycle_id": item.get("lifecycle_id", ""),
                }
                for column_index, (key, _) in enumerate(columns):
                    table.setItem(row_index, column_index, QTableWidgetItem(str(values.get(key, ""))))
            table.setSortingEnabled(True)
            self._replace_chart(
                timeline_layout,
                _lifecycle_timeline_chart(portfolio.get("sequence_lifecycle", []), selected_app),
            )
            table.resizeColumnsToContents()

        application_filter.currentTextChanged.connect(lambda _value: refresh())
        state_filter.currentTextChanged.connect(lambda _value: refresh())
        refresh()

        layout.addWidget(QLabel(
            "Interpretation: 'Not reproduced in latest snapshot' is not a resolution or acceptance decision. "
            "Finding correlation is a heuristic and does not establish a shared root cause. "
            "Comparisons cover only snapshots registered in this local portfolio."
        ))
        export_button = QPushButton("Export portfolio dashboard (HTML)")
        export_button.clicked.connect(self._export_portfolio_html)
        layout.addWidget(export_button)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Application lifecycle")



    def _build_document_history_workspace(self):
        """Visualise reconstructed document timelines, replacement chains and state deltas."""
        metrics = self.document_history_metrics or {}
        page = QWidget()
        layout = QVBoxLayout(page)
        summary = metrics.get("summary", {})
        layout.addWidget(QLabel(
            f"Tracked documents: {summary.get('tracked_documents', 0)}  |  "
            f"Replacement chains: {summary.get('documents_with_replacements', 0)}  |  "
            f"Replacement events: {summary.get('replacement_events', 0)}  |  "
            f"State transitions: {summary.get('state_transitions', 0)}"
        ))
        layout.addWidget(QLabel(
            "Timelines and comparisons are derived from successfully processed v3.2.2 lifecycle events. "
            "They represent active package references, not file-content equivalence or regulatory acceptance."
        ))

        document_rows = metrics.get("document_timelines", [])
        document_filter = QComboBox()
        document_filter.addItem("All documents")
        document_filter.addItems([row["document_id"] for row in document_rows])
        self.document_history_filter = document_filter
        layout.addWidget(QLabel("Select logical document"))
        layout.addWidget(document_filter)

        timeline_holder = QWidget()
        timeline_layout = QVBoxLayout(timeline_holder)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.addWidget(_chart_view(_document_timeline_chart([])))
        layout.addWidget(timeline_holder)

        layout.addWidget(_chart_view(_replacement_chain_chart(
            metrics.get("replacement_chains", [])
        )))
        chain_table = QTableWidget(0, 5)
        chain_table.setHorizontalHeaderLabels([
            "Document ID", "Sequence", "Chain step", "Replaced path", "Replacement path"
        ])
        self.replacement_chain_table = chain_table
        layout.addWidget(QLabel("Replacement-chain transitions"))
        layout.addWidget(chain_table)

        state_table = QTableWidget(0, 6)
        state_table.setHorizontalHeaderLabels([
            "Document ID", "Sequence", "Operation", "Before state",
            "After state", "Reference changes"
        ])
        self.document_state_table = state_table
        layout.addWidget(QLabel("Before / after active-document state"))
        layout.addWidget(state_table)

        def refresh():
            selected = document_filter.currentText()
            selected_rows = [
                row for row in document_rows
                if selected == "All documents" or row["document_id"] == selected
            ]
            selected_events = [
                event for row in selected_rows for event in row.get("events", [])
            ]
            chart_id = selected if selected != "All documents" else "All documents"
            self._replace_chart(
                timeline_layout,
                _document_timeline_chart(selected_events, chart_id),
            )

            chain_rows = []
            for chain in metrics.get("replacement_chains", []):
                if selected != "All documents" and chain["document_id"] != selected:
                    continue
                for step in chain.get("steps", []):
                    chain_rows.append([
                        chain["document_id"], step.get("sequence"),
                        step.get("chain_step"), step.get("from_href"),
                        step.get("to_href"),
                    ])
            chain_table.setRowCount(len(chain_rows))
            for row_index, values in enumerate(chain_rows):
                for column_index, value in enumerate(values):
                    chain_table.setItem(
                        row_index, column_index,
                        QTableWidgetItem("" if value is None else str(value)),
                    )

            state_rows = [
                item for item in metrics.get("state_comparisons", [])
                if selected == "All documents" or item["document_id"] == selected
            ]
            state_table.setRowCount(len(state_rows))
            for row_index, item in enumerate(state_rows):
                changes = []
                if item.get("added_paths"):
                    changes.append("Added: " + ", ".join(item["added_paths"]))
                if item.get("removed_paths"):
                    changes.append("Removed: " + ", ".join(item["removed_paths"]))
                values = [
                    item.get("document_id"), item.get("sequence"), item.get("operation"),
                    " | ".join(item.get("before_state", [])) or "(not active)",
                    " | ".join(item.get("after_state", [])) or "(not active)",
                    "; ".join(changes) or "No reference change",
                ]
                for column_index, value in enumerate(values):
                    state_table.setItem(
                        row_index, column_index,
                        QTableWidgetItem(str(value)),
                    )
            for table in (chain_table, state_table):
                table.resizeColumnsToContents()

        document_filter.currentTextChanged.connect(lambda _value: refresh())
        refresh()
        layout.addWidget(QLabel(metrics.get("interpretation", "")))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Document history")

    def _build_remediation_workspace(self):
        """Compare remediation plan progress with later imported validation snapshots."""
        portfolio = self.portfolio_metrics or {}
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(
            "A plan is compared with reports generated after its creation date. "
            "Absence from a later report means only 'not reproduced' in that snapshot."
        ))
        summary = portfolio.get("remediation_effectiveness", {})
        layout.addWidget(QLabel(
            f"Plans: {summary.get('plans', 0)}  |  Approved: {summary.get('approved', 0)}  |  "
            f"Verified: {summary.get('verified', 0)}  |  Reproduced after action: "
            f"{summary.get('reproduced_after_action', 0)}  |  Not reproduced: "
            f"{summary.get('not_reproduced_after_action', 0)}  |  Awaiting snapshot: "
            f"{summary.get('awaiting_post_action_snapshot', 0)}"
        ))
        application_filter = QComboBox()
        application_filter.addItem("All applications")
        application_filter.addItems(sorted({
            row.get("application") or "Unspecified"
            for row in portfolio.get("remediation_plans", [])
        }))
        layout.addWidget(QLabel("Filter remediation plans by application"))
        layout.addWidget(application_filter)
        columns = [
            ("project", "Project"), ("application", "Application"),
            ("authority", "Authority"), ("rule_id", "Rule"),
            ("plan_status", "Plan status"), ("owner", "Owner"),
            ("evidence_count", "Evidence"), ("verification_passed", "Checks passed"),
            ("verification_total", "Checks total"), ("approved", "Approved"),
            ("outcome", "Later validation outcome"),
            ("latest_post_action_snapshot", "Latest post-action snapshot"),
        ]
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels([label for _, label in columns])
        table.setSortingEnabled(True)
        self.remediation_table = table
        layout.addWidget(table)

        def refresh():
            selected = application_filter.currentText()
            rows = [
                item for item in portfolio.get("remediation_plans", [])
                if selected == "All applications"
                or (item.get("application") or "Unspecified") == selected
            ]
            table.setSortingEnabled(False)
            table.setRowCount(len(rows))
            for row_index, item in enumerate(rows):
                for column_index, (key, _label) in enumerate(columns):
                    value = item.get(key, "")
                    if key == "approved":
                        value = "Yes" if value else "No"
                    elif value is None:
                        value = "Not available"
                    table.setItem(row_index, column_index, QTableWidgetItem(str(value)))
            table.setSortingEnabled(True)
            table.resizeColumnsToContents()

        application_filter.currentTextChanged.connect(lambda _value: refresh())
        refresh()
        layout.addWidget(QLabel(
            portfolio.get("remediation_interpretation", "")
            + " This view is operational intelligence, not a regulatory compliance or acceptance score."
        ))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Remediation effectiveness")

    def _show_lifecycle_detail(self, row, _column):
        lifecycle_id_item = self.lifecycle_table.item(row, self.lifecycle_table.columnCount() - 1)
        if lifecycle_id_item is None:
            return
        lifecycle_id = lifecycle_id_item.text()
        selected = next(
            (item for item in (self.portfolio_metrics or {}).get("finding_lifecycle", [])
             if item.get("lifecycle_id") == lifecycle_id),
            None,
        )
        if selected is None:
            return

        details = {
            "finding_identity": {
                "lifecycle_id": selected.get("lifecycle_id"),
                "rule_id": selected.get("rule_id"),
                "message": selected.get("message"),
                "canonical_path": selected.get("canonical_path"),
                "lifecycle_state": selected.get("state"),
                "observed_sequences": selected.get("observed_sequences", []),
                "first_seen": selected.get("first_seen"),
                "last_seen": selected.get("last_seen"),
                "snapshot_count": selected.get("snapshot_count"),
                "occurrence_count": selected.get("occurrence_count"),
            },
            "source_validation_report_evidence": selected.get("evidence", []),
            "reviewer_audit_history": selected.get("reviewer_history", []),
            "interpretation": (
                "Validation evidence is preserved separately from reviewer decisions. "
                "A finding absent from a later snapshot is not proof of remediation or authority acceptance. "
                "Audit events are locally stored reviewer history and are not cryptographically tamper-proof."
            ),
        }
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Finding drill-down | {selected.get('rule_id', 'Finding')}")
        dialog.resize(900, 650)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(
            "Source snapshots, original diagnostic details, reviewer disposition and audit events. "
            "Report snapshot paths refer to the local portfolio snapshot store."
        ))
        viewer = QPlainTextEdit()
        viewer.setReadOnly(True)
        viewer.setPlainText(json.dumps(details, indent=2, ensure_ascii=False))
        layout.addWidget(viewer)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def _export_portfolio_html(self):
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export portfolio dashboard", "ectd-portfolio-intelligence.html",
            "HTML dashboard (*.html)",
        )
        if not destination:
            return
        try:
            write_portfolio_html(self.portfolio_metrics or {}, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Portfolio exported", f"Saved portfolio dashboard:\\n{destination}")

    def _export_html(self):
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export management dashboard", "ectd-management-dashboard.html", "HTML dashboard (*.html)"
        )
        if not destination:
            return
        try:
            write_management_html(self.metrics, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Dashboard exported", f"Saved management dashboard:\n{destination}")

    def _export_csv(self):
        destination, _ = QFileDialog.getSaveFileName(
            self, "Export management analytics", "ectd-management-analytics.csv", "CSV analytics (*.csv)"
        )
        if not destination:
            return
        try:
            write_management_csv(self.metrics, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Analytics exported", f"Saved management analytics:\n{destination}")
