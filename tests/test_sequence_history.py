from pathlib import Path

import pytest

from open_ectd_validator.sequence_history import (
    build_sequence_history,
    write_sequence_history_report,
)


XLINK = "http://www.w3.org/1999/xlink"


def _sequence(root: Path, number: str, leaves: str, files=()):
    folder = root / number
    folder.mkdir(parents=True)
    (folder / "index.xml").write_text(
        f'<root xmlns:xlink="{XLINK}">{leaves}</root>', encoding="utf-8"
    )
    for name in files:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")


def test_reconstructs_new_append_replace_and_delete_across_sequences(tmp_path):
    _sequence(
        tmp_path, "0001",
        '<leaf ID="a" operation="New" xlink:href="m3/original.pdf" title="Original"/>',
        ["m3/original.pdf"],
    )
    _sequence(
        tmp_path, "0002",
        '<leaf ID="b" operation="Append" modified-file="m3/original.pdf" '
        'xlink:href="m3/appendix.pdf" title="Appendix"/>'
        '<leaf ID="c" operation="Replace" modified-file="m3/original.pdf" '
        'xlink:href="m3/revised.pdf" title="Revised"/>',
        ["m3/appendix.pdf", "m3/revised.pdf"],
    )
    _sequence(
        tmp_path, "0003",
        '<leaf ID="d" operation="Delete" modified-file="m3/appendix.pdf"/>',
    )

    result = build_sequence_history(tmp_path)
    active = {item["href"]: item for item in result["active_documents"]}

    assert set(active) == {"m3/revised.pdf"}
    assert active["m3/revised.pdf"]["last_operation"] == "replace"
    assert [item["operation"] for item in result["events"]] == [
        "new", "append", "replace", "delete"
    ]
    assert [item["status"] for item in result["events"]] == [
        "added", "appended", "replaced", "deleted"
    ]
    assert len({item["document_id"] for item in result["events"]}) == 1
    assert result["summary"]["active_documents"] == 1
    assert result["operation_counts"] == {
        "append": 1, "delete": 1, "new": 1, "replace": 1
    }


def test_missing_operation_defaults_to_new_and_missing_file_is_reported(tmp_path):
    _sequence(tmp_path, "0001", '<leaf xlink:href="m1/form.pdf"/>')
    result = build_sequence_history(tmp_path)

    assert result["events"][0]["operation"] == "new"
    assert result["events"][0]["status"] == "added"
    assert any(x["code"] == "DOCUMENT_FILE_MISSING" for x in result["issues"])


def test_unresolved_and_ambiguous_modified_file_references_are_not_guessed(tmp_path):
    _sequence(
        tmp_path, "0001",
        '<leaf operation="New" xlink:href="a/shared.pdf"/>'
        '<leaf operation="New" xlink:href="b/shared.pdf"/>',
    )
    _sequence(
        tmp_path, "0002",
        '<leaf operation="Replace" modified-file="missing.pdf" '
        'xlink:href="replacement.pdf"/>'
        '<leaf operation="Delete" modified-file="shared.pdf"/>',
    )
    result = build_sequence_history(tmp_path)

    codes = {issue["code"] for issue in result["issues"]}
    assert "MODIFIED_FILE_UNRESOLVED" in codes
    assert "MODIFIED_FILE_AMBIGUOUS" in codes
    assert {x["href"] for x in result["active_documents"]} == {
        "a/shared.pdf", "b/shared.pdf"
    }


def test_rejects_traversal_href_and_modified_file(tmp_path):
    _sequence(
        tmp_path, "0001",
        '<leaf operation="New" xlink:href="../outside.pdf"/>'
        '<leaf operation="Delete" modified-file="../../outside.pdf"/>',
    )
    result = build_sequence_history(tmp_path)

    assert result["events"][0]["status"] == "invalid_href"
    assert result["events"][1]["status"] == "missing_modified_file"
    assert result["active_documents"] == []


def test_reports_missing_and_unreadable_sequence_indexes(tmp_path):
    (tmp_path / "0001").mkdir()
    (tmp_path / "0002").mkdir()
    (tmp_path / "0002" / "index.xml").write_text("<root>", encoding="utf-8")

    result = build_sequence_history(tmp_path)
    assert {x["code"] for x in result["issues"]} == {
        "SEQUENCE_INDEX_MISSING", "SEQUENCE_INDEX_UNREADABLE"
    }


def test_rejects_v4_until_context_of_use_adapter_exists(tmp_path):
    with pytest.raises(ValueError, match="not registered"):
        build_sequence_history(tmp_path, ectd_version="4.0")


def test_json_report_is_written_without_changing_submission(tmp_path):
    _sequence(tmp_path, "0001", '<leaf xlink:href="m1/doc.pdf"/>')
    report_path = tmp_path.parent / "history.json"
    result = build_sequence_history(tmp_path)
    write_sequence_history_report(result, report_path)

    assert report_path.is_file()
    assert '"active_documents": 1' in report_path.read_text(encoding="utf-8")
    assert (tmp_path / "0001" / "index.xml").is_file()


def test_complex_replace_chain_preserves_identity_and_retires_each_predecessor(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" operation="New" xlink:href="m3/v1.pdf"/>',
        ["m3/v1.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="b" operation="Replace" modified-file="../0001/index.xml#a" xlink:href="m3/v2.pdf"/>',
        ["m3/v2.pdf"])
    _sequence(tmp_path, "0003",
        '<leaf ID="c" operation="Replace" modified-file="../0002/index.xml#b" xlink:href="m3/v3.pdf"/>',
        ["m3/v3.pdf"])
    _sequence(tmp_path, "0004",
        '<leaf ID="d" operation="Replace" modified-file="../0003/index.xml#c" xlink:href="m3/v4.pdf"/>',
        ["m3/v4.pdf"])

    result = build_sequence_history(tmp_path)

    assert [item["href"] for item in result["active_documents"]] == ["m3/v4.pdf"]
    assert len({item["document_id"] for item in result["events"]}) == 1
    assert [item["status"] for item in result["events"]] == [
        "added", "replaced", "replaced", "replaced"
    ]


def test_append_chain_then_delete_appended_document_keeps_original_active(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" operation="New" xlink:href="m5/report.pdf"/>',
        ["m5/report.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="b" operation="Append" modified-file="m5/report.pdf" xlink:href="m5/report-annex-a.pdf"/>',
        ["m5/report-annex-a.pdf"])
    _sequence(tmp_path, "0003",
        '<leaf ID="c" operation="Append" modified-file="m5/report-annex-a.pdf" xlink:href="m5/report-annex-b.pdf"/>',
        ["m5/report-annex-b.pdf"])
    _sequence(tmp_path, "0004",
        '<leaf ID="d" operation="Delete" modified-file="m5/report-annex-b.pdf"/>')

    result = build_sequence_history(tmp_path)
    active = {item["href"]: item for item in result["active_documents"]}

    assert set(active) == {"m5/report.pdf", "m5/report-annex-a.pdf"}
    assert active["m5/report.pdf"]["document_id"] == active["m5/report-annex-a.pdf"]["document_id"]
    assert [event["status"] for event in result["events"]] == [
        "added", "appended", "appended", "deleted"
    ]


def test_replace_path_collision_does_not_retire_target_or_overwrite_active_document(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" operation="New" xlink:href="m3/original.pdf"/>',
        ["m3/original.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="b" operation="New" xlink:href="m3/other.pdf"/>'
        '<leaf ID="c" operation="Replace" modified-file="m3/original.pdf" xlink:href="m3/other.pdf"/>',
        ["m3/other.pdf"])

    result = build_sequence_history(tmp_path)

    assert {item["package_path"] for item in result["active_documents"]} == {
        "0001/m3/original.pdf", "0002/m3/other.pdf"
    }
    assert result["events"][-1]["status"] == "duplicate_active_href"
    assert any(issue["code"] == "DUPLICATE_ACTIVE_DOCUMENT_REFERENCE" for issue in result["issues"])


def test_sequence_history_rejects_symlinked_file_reference(tmp_path):
    outside = tmp_path.parent / "outside-document.pdf"
    outside.write_bytes(b"outside")
    _sequence(tmp_path, "0001",
        '<leaf ID="a" operation="New" xlink:href="m3/document.pdf"/>')
    link = tmp_path / "0001" / "m3"
    link.symlink_to(outside.parent, target_is_directory=True)

    result = build_sequence_history(tmp_path)

    assert result["events"][0]["status"] == "added"
    assert any(issue["code"] == "DOCUMENT_FILE_MISSING" for issue in result["issues"])
    assert result["active_documents"][0]["file_present"] is False


def test_modified_file_index_leaf_reference_resolves_replace_and_delete(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="source-1" operation="New" xlink:href="m3/original.pdf"/>',
        ["m3/original.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="replacement-1" operation="Replace" '
        'modified-file="../0001/index.xml#source-1" xlink:href="m3/replacement.pdf"/>',
        ["m3/replacement.pdf"])
    _sequence(tmp_path, "0003",
        '<leaf ID="delete-1" operation="Delete" '
        'modified-file="../0002/index.xml#replacement-1"/>')

    result = build_sequence_history(tmp_path)

    assert [event["status"] for event in result["events"]] == [
        "added", "replaced", "deleted"
    ]
    assert result["active_documents"] == []
    assert result["events"][1]["resolved_target"] == "m3/original.pdf"
    assert result["events"][2]["resolved_target"] == "m3/replacement.pdf"


def test_modified_file_index_reference_rejects_future_sequence_and_unknown_leaf(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" operation="Replace" '
        'modified-file="../0002/index.xml#later" xlink:href="m3/new.pdf"/>',
        ["m3/new.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="later" operation="New" xlink:href="m3/later.pdf"/>',
        ["m3/later.pdf"])

    result = build_sequence_history(tmp_path)

    assert result["events"][0]["status"] == "unresolved_modified_file"
    assert any(
        issue.get("detail_code") == "invalid_modified_file_index_reference"
        for issue in result["issues"]
    )


def test_modified_file_index_reference_rejects_duplicate_target_leaf_ids(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="dup" operation="New" xlink:href="m3/a.pdf"/>'
        '<leaf ID="dup" operation="New" xlink:href="m3/b.pdf"/>',
        ["m3/a.pdf", "m3/b.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="c" operation="Replace" '
        'modified-file="../0001/index.xml#dup" xlink:href="m3/c.pdf"/>',
        ["m3/c.pdf"])

    result = build_sequence_history(tmp_path)

    assert result["events"][-1]["status"] == "unresolved_modified_file"
    assert any(
        issue.get("detail_code") == "ambiguous_modified_file_index_reference"
        for issue in result["issues"]
    )


def test_same_relative_href_in_later_sequence_is_a_distinct_package_path(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" operation="New" xlink:href="m3/report.pdf"/>',
        ["m3/report.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="b" operation="New" xlink:href="m3/report.pdf"/>',
        ["m3/report.pdf"])

    result = build_sequence_history(tmp_path)

    assert {item["package_path"] for item in result["active_documents"]} == {
        "0001/m3/report.pdf", "0002/m3/report.pdf"
    }
    assert len({item["document_id"] for item in result["active_documents"]}) == 2
