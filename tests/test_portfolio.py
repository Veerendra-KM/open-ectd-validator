from datetime import datetime, timezone

from open_ectd_validator.portfolio import build_portfolio_metrics, render_portfolio_html
from open_ectd_validator.resolution import update_resolution


def test_audit_trail_preserves_previous_and_new_values():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    first = update_resolution({"resolutions": {}}, "finding-1", status="In Review",
                              reviewer="Reviewer A", updated_at=start)
    second = update_resolution(first, "finding-1", status="Resolved",
                               reviewer="Reviewer B",
                               updated_at=datetime(2026, 12, 2, tzinfo=timezone.utc))
    events = second["audit_events"]
    assert len(events) == 2
    assert events[0]["changes"]["status"] == {"previous": "Open", "new": "In Review"}
    assert events[1]["changes"]["status"] == {"previous": "In Review", "new": "Resolved"}
    assert events[1]["actor"] == "Reviewer B"
    assert len(first["audit_events"]) == 1


def test_portfolio_aggregates_authorities_rules_and_overdue_reviews():
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    old = "2026-12-01T00:00:00+00:00"
    projects = [
        {
            "metadata": {"project": "Project A", "product": "Drug A",
                         "application": "NDA 123", "authority": "FDA"},
            "reports": [{"generated_at": "2026-12-09T00:00:00+00:00",
                         "summary": {"total_findings": 2, "errors": 1, "warnings": 1},
                         "findings": [
                             {"finding_id": "f1", "rule_id": "XML-001", "severity": "ERROR"},
                             {"finding_id": "f2", "rule_id": "XML-001", "severity": "WARNING"},
                         ]}],
            "resolutions": {"resolutions": {
                "f1": {"status": "Open", "reviewer": "Reviewer A", "created_at": old},
                "f2": {"status": "Resolved", "reviewer": "Reviewer B"},
            }},
        },
        {
            "metadata": {"project": "Project B", "product": "Drug B",
                         "application": "MAA 456", "authority": "EMA"},
            "reports": [{"generated_at": "2026-12-08T00:00:00+00:00",
                         "findings": [{"finding_id": "f3", "rule_id": "PDF-002",
                                       "severity": "ERROR"}]}],
        },
    ]
    metrics = build_portfolio_metrics(projects, as_of=now, overdue_after_hours=72)
    assert metrics["project_count"] == 2
    assert metrics["latest_finding_count"] == 3
    assert metrics["by_authority"] == [{"authority": "EMA", "projects": 1},
                                       {"authority": "FDA", "projects": 1}]
    assert metrics["recurring_rules"][0] == {"rule_id": "XML-001", "count": 2}
    assert len(metrics["overdue_reviews"]) == 1
    assert metrics["overdue_reviews"][0]["finding_id"] == "f1"
    assert len(metrics["quality_trends"]) == 2


def test_portfolio_html_escapes_untrusted_metadata():
    metrics = build_portfolio_metrics([{
        "metadata": {"project": "<script>alert(1)</script>", "authority": "FDA"},
        "reports": [],
    }])
    output = render_portfolio_html(metrics)
    assert "<script>alert(1)</script>" not in output
    assert "&lt;script&gt;" in output


def test_remediation_effectiveness_compares_post_action_snapshots_without_claiming_causation():
    projects = [{
        "metadata": {"project": "Project A", "product": "Drug A",
                     "application": "NDA 123", "authority": "FDA"},
        "reports": [
            {"generated_at": "2026-12-01T00:00:00+00:00", "findings": [
                {"finding_id": "f1", "rule_id": "FDA-CRIT-1306"},
                {"finding_id": "f2", "rule_id": "FDA-CRIT-0002"},
            ]},
            {"generated_at": "2026-12-05T00:00:00+00:00", "findings": [
                {"finding_id": "f2", "rule_id": "FDA-CRIT-0002"},
            ]},
        ],
        "resolutions": {"resolutions": {}, "audit_events": [], "remediation_plans": {
            "f1": {
                "finding_id": "f1", "rule_id": "FDA-CRIT-1306",
                "status": "Verified", "owner": "Publishing",
                "created_at": "2026-12-02T00:00:00+00:00",
                "evidence": [{"evidence_id": "e1"}],
                "verification_steps": [{"status": "Pass"}],
                "approval": {"approved": True, "reviewer": "QA Lead"},
            },
            "f2": {
                "finding_id": "f2", "rule_id": "FDA-CRIT-0002",
                "status": "In Progress", "owner": "Regulatory",
                "created_at": "2026-12-02T00:00:00+00:00",
                "evidence": [], "verification_steps": [],
                "approval": {"approved": False},
            },
        }},
    }]
    metrics = build_portfolio_metrics(projects)
    summary = metrics["remediation_effectiveness"]
    assert summary["plans"] == 2
    assert summary["approved"] == 1
    assert summary["not_reproduced_after_action"] == 1
    assert summary["reproduced_after_action"] == 1
    rows = {row["finding_id"]: row for row in metrics["remediation_plans"]}
    assert rows["f1"]["outcome"] == "Not reproduced after action"
    assert rows["f1"]["approved"] is True
    assert rows["f2"]["outcome"] == "Reproduced after action"
    assert "does not establish causation" in metrics["remediation_interpretation"]


def test_remediation_effectiveness_awaits_post_action_snapshot():
    metrics = build_portfolio_metrics([{
        "metadata": {"project": "P1"},
        "reports": [{"generated_at": "2026-12-01T00:00:00+00:00",
                     "findings": [{"finding_id": "f1"}]}],
        "resolutions": {"remediation_plans": {
            "f1": {"finding_id": "f1", "created_at": "2026-12-02T00:00:00+00:00",
                  "verification_steps": [], "evidence": [], "approval": {"approved": False}}
        }},
    }])
    assert metrics["remediation_plans"][0]["outcome"] == "Awaiting post-action snapshot"


def test_portfolio_html_includes_remediation_effectiveness_and_escapes_plan_fields():
    metrics = build_portfolio_metrics([{
        "metadata": {"project": "P1"},
        "reports": [],
        "resolutions": {"remediation_plans": {
            "f1": {"finding_id": "f1", "rule_id": "<script>", "owner": "QA",
                  "created_at": "2026-12-02T00:00:00+00:00",
                  "verification_steps": [], "evidence": [], "approval": {"approved": False}}
        }},
    }])
    output = render_portfolio_html(metrics)
    assert "Remediation effectiveness" in output
    assert "<script>" not in output
    assert "&lt;script&gt;" in output
