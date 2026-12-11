from datetime import datetime, timedelta, timezone

from open_ectd_validator.impact_portfolio import (
    build_impact_portfolio_metrics, filter_impact_reviews,
    render_impact_portfolio_html,
)


def _store():
    now = datetime(2026, 12, 11, tzinfo=timezone.utc)
    return now, {
        "reviews": [
            {"review_id": "r1", "project_id": "P1", "product": "Drug A",
             "application": "NDA 1", "authority": "FDA", "status": "Pending",
             "owner": "Alice", "created_at": (now-timedelta(hours=100)).isoformat(),
             "candidate_impact": {"module_id": "M3", "candidate_sections": ["3.2.S.1.2"]}},
            {"review_id": "r2", "project_id": "P1", "product": "Drug A",
             "application": "NDA 1", "authority": "FDA", "status": "Confirmed",
             "owner": "Bob", "created_at": now.isoformat(),
             "candidate_impact": {"module_id": "M5", "candidate_sections": ["5.3"]}},
            {"review_id": "r3", "project_id": "P2", "product": "Drug B",
             "application": "MAA 2", "authority": "EMA", "status": "In Review",
             "owner": "", "created_at": (now-timedelta(hours=20)).isoformat(),
             "candidate_impact": {"module_id": "M3", "candidate_sections": []}},
        ],
        "audit_events": [{"event_type": "impact_review_updated",
                          "changes": {"status": {"previous": "Pending", "new": "Confirmed"}}}],
    }


def test_portfolio_metrics_group_applications_modules_owners_and_overdue():
    now, store = _store()
    metrics = build_impact_portfolio_metrics(store, as_of=now)
    assert metrics["total_reviews"] == 3
    assert metrics["active_reviews"] == 2
    assert metrics["confirmed"] == 1
    assert metrics["overdue_count"] == 1
    assert metrics["module_distribution"] == {"M3": 2, "M5": 1}
    assert len(metrics["applications"]) == 2
    assert metrics["owner_workload"]["Unassigned"] == 1
    assert metrics["decision_event_count"] == 1


def test_portfolio_filters_compose():
    _, store = _store()
    rows = filter_impact_reviews(
        store, project_id="P1", authority="FDA", status="Pending", owner="Alice"
    )
    assert [item["review_id"] for item in rows] == ["r1"]


def test_portfolio_html_escapes_user_content_and_explains_limits():
    _, store = _store()
    store["reviews"][0]["product"] = "<script>alert(1)</script>"
    metrics = build_impact_portfolio_metrics(store)
    html = render_impact_portfolio_html(metrics, store["reviews"])
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "not a regulatory deadline" in html
