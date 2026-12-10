from open_ectd_validator.portfolio import build_portfolio_metrics, render_portfolio_html


def test_portfolio_exposes_sequence_aware_finding_lifecycle():
    projects = [{
        "metadata": {"project": "NDA-1", "product": "Drug A",
                     "application": "NDA 123", "authority": "FDA"},
        "reports": [
            {"generated_at": "2026-12-01T00:00:00Z", "findings": [
                {"rule_id": "REF-001", "path": "0001/m3/file.pdf",
                 "message": "Missing referenced file"}
            ]},
            {"generated_at": "2026-12-02T00:00:00Z", "findings": [
                {"rule_id": "REF-001", "path": "0002/m3/file.pdf",
                 "message": "Missing referenced file"}
            ]},
        ],
    }]
    metrics = build_portfolio_metrics(projects)
    assert metrics["lifecycle_summary"]["recurring_across_sequences"] == 1
    item = metrics["finding_lifecycle"][0]
    assert item["project"] == "NDA-1"
    assert item["application"] == "NDA 123"
    assert item["observed_sequences"] == ["0001", "0002"]
    assert metrics["sequence_lifecycle"][1]["sequence_counts"] == [
        {"sequence": "0002", "count": 1}
    ]


def test_portfolio_html_explains_non_reproduction_and_renders_lifecycle():
    metrics = build_portfolio_metrics([{
        "metadata": {"project": "NDA-1"},
        "reports": [
            {"generated_at": "2026-12-01", "findings": [
                {"rule_id": "XML-001", "path": "0001/m1/index.xml",
                 "message": "Malformed XML"}
            ]},
            {"generated_at": "2026-12-02", "findings": []},
        ],
    }])
    output = render_portfolio_html(metrics)
    assert "Sequence lifecycle" in output
    assert "Not reproduced in latest snapshot" in output
    assert "not proof of remediation" in output



def test_lifecycle_records_keep_source_evidence_and_reviewer_audit_history():
    projects = [{
        "metadata": {"project": "NDA-2", "application": "NDA 456", "authority": "FDA"},
        "reports": [
            {"generated_at": "2026-12-01T00:00:00Z", "findings": [{
                "finding_id": "finding-a", "rule_id": "REF-001",
                "path": "0001/m3/file.pdf", "message": "Missing referenced file",
                "severity": "ERROR", "line": 12, "source": "leaf-reference",
                "technical_detail": "Referenced target does not exist",
                "recommendation": "Restore the referenced document",
            }]},
            {"generated_at": "2026-12-02T00:00:00Z", "findings": [{
                "finding_id": "finding-b", "rule_id": "REF-001",
                "path": "0002/m3/file.pdf", "message": "Missing referenced file",
                "severity": "ERROR", "line": 12, "source": "leaf-reference",
                "technical_detail": "Referenced target does not exist",
            }]},
        ],
        "resolutions": {
            "resolutions": {
                "finding-a": {"status": "In Review", "reviewer": "Reviewer A",
                              "comment": "Checking source document", "updated_at": "2026-12-01T12:00:00Z"},
                "finding-b": {"status": "Open", "reviewer": "Reviewer B"},
            },
            "audit_events": [{
                "event_id": "event-1", "finding_id": "finding-a",
                "occurred_at": "2026-12-01T12:00:00Z", "actor": "Reviewer A",
                "event_type": "review_decision_updated",
                "changes": {"status": {"previous": "Open", "new": "In Review"}},
            }],
        },
    }]
    metrics = build_portfolio_metrics(projects)
    item = metrics["finding_lifecycle"][0]
    assert len(item["evidence"]) == 2
    assert item["evidence"][0]["finding_id"] == "finding-a"
    assert item["evidence"][0]["severity"] == "ERROR"
    assert item["evidence"][0]["line"] == 12
    assert item["evidence"][0]["review_decision"]["reviewer"] == "Reviewer A"
    assert item["reviewer_history"][0]["event_id"] == "event-1"
    assert item["reviewer_history"][0]["changes"]["status"]["new"] == "In Review"
