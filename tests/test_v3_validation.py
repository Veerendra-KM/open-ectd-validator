from pathlib import Path

from open_ectd_validator.v3_validation import (
    validate_v3_index_structure, validate_v3_lifecycle_history, validate_v3_package,
)

XLINK = "http://www.w3.org/1999/xlink"


def _sequence(root: Path, number: str, body: str, files=()):
    folder = root / number
    folder.mkdir(parents=True)
    (folder / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}">{body}</ectd>', encoding="utf-8"
    )
    for name in files:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"fixture")


def test_valid_new_leaf_has_no_v3_structural_or_lifecycle_findings(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="leaf-1" title="Protocol" operation="New" xlink:href="m5/protocol.pdf"/>',
        ["m5/protocol.pdf"])
    assert validate_v3_package(tmp_path) == []


def test_index_root_and_required_leaf_metadata_are_checked(tmp_path):
    folder = tmp_path / "0001"
    folder.mkdir()
    (folder / "index.xml").write_text(
        '<not-ectd><leaf operation="New"/></not-ectd>', encoding="utf-8"
    )
    findings = validate_v3_index_structure(tmp_path)
    ids = {item.rule_id for item in findings}
    assert {"V3-INDEX-001", "V3-LEAF-001", "V3-LEAF-002", "V3-LEAF-003"} <= ids


def test_new_leaf_must_not_carry_modified_file(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" operation="New" modified-file="old.pdf" xlink:href="new.pdf"/>',
        ["new.pdf"])
    findings = validate_v3_index_structure(tmp_path)
    assert any(item.rule_id == "V3-LIFE-002" for item in findings)


def test_replace_append_delete_require_modified_file(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" operation="Replace" xlink:href="new.pdf"/>'
        '<leaf ID="b" title="B" operation="Append" xlink:href="append.pdf"/>'
        '<leaf ID="c" title="C" operation="Delete" xlink:href="ignored.pdf"/>',
        ["new.pdf", "append.pdf"])
    findings = validate_v3_index_structure(tmp_path)
    assert len([item for item in findings if item.rule_id == "V3-LIFE-003"]) == 3


def test_unsupported_lifecycle_operation_is_reported(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" operation="Amend" xlink:href="a.pdf"/>',
        ["a.pdf"])
    findings = validate_v3_index_structure(tmp_path)
    assert any(item.rule_id == "V3-LIFE-001" for item in findings)


def test_missing_modified_file_target_is_reported_across_sequences(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" operation="New" xlink:href="m3/original.pdf"/>',
        ["m3/original.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="b" title="B" operation="Replace" modified-file="m3/unknown.pdf" xlink:href="m3/revised.pdf"/>',
        ["m3/revised.pdf"])
    findings = validate_v3_lifecycle_history(tmp_path)
    assert any(item.rule_id == "V3-LIFE-004" for item in findings)


def test_ambiguous_modified_file_is_not_guessed(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" operation="New" xlink:href="a/shared.pdf"/>'
        '<leaf ID="b" title="B" operation="New" xlink:href="b/shared.pdf"/>',
        ["a/shared.pdf", "b/shared.pdf"])
    _sequence(tmp_path, "0002",
        '<leaf ID="c" title="C" operation="Delete" modified-file="shared.pdf"/>')
    findings = validate_v3_lifecycle_history(tmp_path)
    assert any(item.rule_id == "V3-LIFE-005" for item in findings)


def test_missing_document_file_is_reported(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" operation="New" xlink:href="m5/missing.pdf"/>')
    findings = validate_v3_lifecycle_history(tmp_path)
    assert any(item.rule_id == "V3-LEAF-004" for item in findings)


def test_missing_operation_defaults_to_new_for_history(tmp_path):
    _sequence(tmp_path, "0001",
        '<leaf ID="a" title="A" xlink:href="a.pdf"/>', ["a.pdf"])
    assert validate_v3_package(tmp_path) == []
