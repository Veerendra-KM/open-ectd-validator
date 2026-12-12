import hashlib
from pathlib import Path

from open_ectd_validator.validator import validate_submission

XLINK = "http://www.w3.org/1999/xlink"


def _package(tmp_path, href="m3/report.pdf", checksum=None, checksum_type="MD5"):
    sequence = tmp_path / "0001"
    document = sequence / href
    document.parent.mkdir(parents=True)
    document.write_bytes(b"regulatory document")
    checksum_attrs = ""
    if checksum is not None:
        checksum_attrs = f' checksum="{checksum}" checksum-type="{checksum_type}"'
    (sequence / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}"><leaf ID="doc-1" title="Report" '
        f'xlink:href="{href}"{checksum_attrs}/></ectd>',
        encoding="utf-8",
    )
    return sequence, document


def test_leaf_md5_checksum_matches_referenced_file(tmp_path):
    digest = hashlib.md5(b"regulatory document").hexdigest()
    _package(tmp_path, checksum=digest)

    findings = validate_submission(tmp_path)

    assert not [item for item in findings if item.rule_id == "CHK-004"]


def test_leaf_md5_checksum_mismatch_is_reported(tmp_path):
    _package(tmp_path, checksum="0" * 32)

    findings = validate_submission(tmp_path)

    assert any(item.rule_id == "CHK-004" for item in findings)


def test_leaf_checksum_algorithm_is_not_guessed(tmp_path):
    _package(tmp_path, checksum="a" * 64, checksum_type="SHA-256")

    findings = validate_submission(tmp_path)

    assert any(item.rule_id == "CHK-002" for item in findings)


def test_leaf_reference_cannot_escape_its_sequence_even_if_inside_submission(tmp_path):
    sequence = tmp_path / "0001"
    sequence.mkdir()
    prior = tmp_path / "0000"
    prior.mkdir()
    (prior / "document.pdf").write_bytes(b"prior")
    (sequence / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}"><leaf ID="doc-1" title="Report" '
        'xlink:href="../0000/document.pdf"/></ectd>',
        encoding="utf-8",
    )

    findings = validate_submission(tmp_path)

    assert any(item.rule_id == "REF-002" for item in findings)


def test_leaf_reference_rejects_symlinked_file(tmp_path):
    sequence = tmp_path / "0001"
    sequence.mkdir()
    outside = tmp_path.parent / "linked-document.pdf"
    outside.write_bytes(b"outside")
    (sequence / "linked.pdf").symlink_to(outside)
    (sequence / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}"><leaf ID="doc-1" title="Report" '
        'xlink:href="linked.pdf"/></ectd>',
        encoding="utf-8",
    )

    findings = validate_submission(tmp_path)

    assert any(item.rule_id == "REF-002" for item in findings)


def test_unreferenced_module_file_is_reported_as_informational_candidate(tmp_path):
    sequence = tmp_path / "0001"
    module = sequence / "m3"
    module.mkdir(parents=True)
    (module / "referenced.pdf").write_bytes(b"referenced")
    (module / "orphan-candidate.pdf").write_bytes(b"not referenced")
    (sequence / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}"><leaf ID="doc-1" title="Report" '
        'xlink:href="m3/referenced.pdf"/></ectd>',
        encoding="utf-8",
    )

    findings = validate_submission(tmp_path)

    orphan_findings = [item for item in findings if item.rule_id == "SEQ-004"]
    assert len(orphan_findings) == 1
    assert orphan_findings[0].severity == "INFO"
    assert orphan_findings[0].path.endswith("orphan-candidate.pdf")


def test_missing_sequence_index_md5_is_reported_for_review(tmp_path):
    sequence, _ = _package(tmp_path)

    findings = validate_submission(tmp_path)

    assert any(item.rule_id == "MD5-000" and item.severity == "WARNING" for item in findings)
