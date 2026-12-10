import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtCharts import QChart

from open_ectd_validator.visual_analytics import (
    VisualAnalyticsDialog, _line_chart, _module_chart, _reviewer_chart, _rule_chart,
)
from open_ectd_validator.dashboard import build_dashboard_metrics


def _app():
    return QApplication.instance() or QApplication([])


def _metrics():
    reports = [
        {"generated_at": "2026-12-09", "findings": [
            {"finding_id": "a", "severity": "ERROR", "rule_id": "R1", "path": "0001/m1/a.xml"}
        ]},
        {"generated_at": "2026-12-10", "findings": [
            {"finding_id": "a", "severity": "ERROR", "rule_id": "R1", "path": "0001/m1/a.xml"},
            {"finding_id": "b", "severity": "WARNING", "rule_id": "R2", "path": "0002/m3/b.xml"}
        ]},
    ]
    store = {"resolutions": {
        "a": {"status": "Resolved", "reviewer": "Reviewer A"},
        "b": {"status": "Open", "reviewer": "Reviewer B"},
    }}
    return reports, store, build_dashboard_metrics(reports, store)


def test_chart_builders_return_qcharts():
    _app()
    reports, store, metrics = _metrics()
    for chart in (_line_chart(metrics), _module_chart(metrics), _reviewer_chart(metrics), _rule_chart(metrics)):
        assert isinstance(chart, QChart)
        assert chart.series()


def test_visual_analytics_dialog_builds_tabs_offscreen():
    _app()
    reports, store, _ = _metrics()
    dialog = VisualAnalyticsDialog(reports, store)
    assert dialog.tabs.count() == 5
    assert dialog.tabs.tabText(1) == "Module heatmap"
    assert dialog.tabs.tabText(2) == "Reviewer performance"
    dialog.close()
