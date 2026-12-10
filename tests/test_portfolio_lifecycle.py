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
