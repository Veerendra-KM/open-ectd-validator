from open_ectd_validator.lifecycle import build_lifecycle_metrics


def test_tracks_same_finding_across_sequence_numbers():
    reports = [
        {"generated_at": "2026-12-01T00:00:00Z", "findings": [
            {"rule_id": "REF-001", "path": "0001/m3/3.2.spc/file.pdf",
             "message": "Missing referenced file"}
        ]},
        {"generated_at": "2026-12-02T00:00:00Z", "findings": [
            {"rule_id": "REF-001", "path": "0002/m3/3.2.spc/file.pdf",
             "message": "Missing referenced file"}
        ]},
    ]
    result = build_lifecycle_metrics(reports, project="NDA-1")
    item = result["findings"][0]
    assert item["state"] == "Recurring across sequences"
    assert item["observed_sequences"] == ["0001", "0002"]
    assert item["snapshot_count"] == 2
    assert item["canonical_path"] == "m3/3.2.spc/file.pdf"


def test_marks_absent_latest_finding_as_not_reproduced_not_resolved():
    reports = [
        {"generated_at": "2026-12-01T00:00:00Z", "findings": [
            {"rule_id": "XML-001", "path": "0001/m1/index.xml", "message": "Bad XML"}
        ]},
        {"generated_at": "2026-12-02T00:00:00Z", "findings": []},
    ]
    result = build_lifecycle_metrics(reports)
    item = result["findings"][0]
    assert item["state"] == "Not reproduced in latest snapshot"
    assert item["present_in_latest_snapshot"] is False
    assert "not proof of remediation" in result["interpretation"]


def test_distinguishes_persistent_and_one_time_findings():
    reports = [
        {"generated_at": "2026-12-01", "findings": [
            {"rule_id": "PDF-001", "path": "0001/m5/doc.pdf", "message": "Bad PDF"},
            {"rule_id": "REF-002", "path": "0001/m3/a.pdf", "message": "Missing file"},
        ]},
        {"generated_at": "2026-12-02", "findings": [
            {"rule_id": "PDF-001", "path": "0001/m5/doc.pdf", "message": "Bad PDF"},
        ]},
    ]
    result = build_lifecycle_metrics(reports)
    states = {item["rule_id"]: item["state"] for item in result["findings"]}
    assert states["PDF-001"] == "Persistent in latest snapshot"
    assert states["REF-002"] == "Not reproduced in latest snapshot"
    assert result["timeline"][0]["sequence_counts"][0]["sequence"] == "0001"


def test_keeps_different_messages_separate():
    reports = [{"findings": [
        {"rule_id": "REF-001", "path": "0001/m3/a.pdf", "message": "Missing A"},
        {"rule_id": "REF-001", "path": "0002/m3/a.pdf", "message": "Missing B"},
    ]}]
    result = build_lifecycle_metrics(reports)
    assert len(result["findings"]) == 2
