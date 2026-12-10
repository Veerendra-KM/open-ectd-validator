"""Interactive Qt Charts workspace for validation and publishing quality analytics."""

from collections import defaultdict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush, QPainter
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)
from PySide6.QtCharts import (
    QBarCategoryAxis, QBarSet, QBarSeries, QChart, QChartView,
    QLineSeries, QValueAxis,
)

from .dashboard import build_dashboard_metrics
from .management_export import write_management_csv, write_management_html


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

class VisualAnalyticsDialog(QDialog):
    """Tabbed interactive charts, heatmap, reviewer analytics and management exports."""

    def __init__(self, reports, store, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Open eCTD Validator | Visual Analytics")
        self.resize(1180, 820)
        self.reports = reports
        self.store = store
        self.metrics = build_dashboard_metrics(reports, store)
        self.score_inputs = {"severity_weights": {}, "status_multipliers": {}}
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self._build_overview()
        self._build_heatmap()
        self._build_reviewers()
        self._build_rules()
        self._build_exports()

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
