from open_ectd_validator.sequence_history_analytics import build_document_history_metrics


def _history():
    return {
        "events": [
            {"sequence": "0001", "ordinal": 1, "document_id": "doc-1",
             "operation": "new", "href": "m3/original.pdf", "status": "added"},
            {"sequence": "0002", "ordinal": 1, "document_id": "doc-1",
             "operation": "replace", "href": "m3/revised.pdf",
             "resolved_target": "m3/original.pdf", "status": "replaced"},
            {"sequence": "0003", "ordinal": 1, "document_id": "doc-1",
             "operation": "replace", "href": "m3/final.pdf",
             "resolved_target": "m3/revised.pdf", "status": "replaced"},
            {"sequence": "0004", "ordinal": 1, "document_id": "doc-1",
             "operation": "append", "href": "m3/annex.pdf",
             "resolved_target": "m3/final.pdf", "status": "appended"},
            {"sequence": "0005", "ordinal": 1, "document_id": "doc-1",
             "operation": "delete", "href": None,
             "resolved_target": "m3/annex.pdf", "status": "deleted"},
        ]
    }


def test_builds_document_timeline_in_sequence_order():
    metrics = build_document_history_metrics(_history())
    assert metrics["summary"]["tracked_documents"] == 1
    timeline = metrics["document_timelines"][0]
    assert timeline["document_id"] == "doc-1"
    assert [event["operation"] for event in timeline["events"]] == [
        "new", "replace", "replace", "append", "delete"
    ]
    assert timeline["first_sequence"] == "0001"
    assert timeline["last_sequence"] == "0005"


def test_replacement_chain_connects_previous_and_replacement_paths():
    metrics = build_document_history_metrics(_history())
    chain = metrics["replacement_chains"][0]
    assert chain["replacement_count"] == 2
    assert [(step["from_href"], step["to_href"]) for step in chain["steps"]] == [
        ("m3/original.pdf", "m3/revised.pdf"),
        ("m3/revised.pdf", "m3/final.pdf"),
    ]
    assert chain["current_path"] == "m3/final.pdf"


def test_before_after_comparison_tracks_active_reference_set():
    metrics = build_document_history_metrics(_history())
    transitions = metrics["state_comparisons"]
    assert transitions[0]["before_state"] == []
    assert transitions[0]["after_state"] == ["m3/original.pdf"]
    assert transitions[1]["removed_paths"] == ["m3/original.pdf"]
    assert transitions[1]["added_paths"] == ["m3/revised.pdf"]
    assert transitions[3]["after_state"] == ["m3/annex.pdf", "m3/final.pdf"]
    assert transitions[4]["removed_paths"] == ["m3/annex.pdf"]
    assert transitions[4]["after_state"] == ["m3/final.pdf"]


def test_unprocessed_events_do_not_mutate_document_state():
    history = _history()
    history["events"].insert(1, {
        "sequence": "0001", "document_id": "doc-1", "operation": "replace",
        "href": "m3/unsafe.pdf", "status": "unresolved_modified_file",
    })
    metrics = build_document_history_metrics(history)
    assert len(metrics["state_comparisons"]) == 5
    assert len(metrics["document_timelines"][0]["events"]) == 6
