from pathlib import Path

from open_ectd_validator.validator import validate_stf_documents, validate_submission

XLINK = "http://www.w3.org/1999/xlink"


def _stf_dtd(path: Path) -> Path:
    path.write_text(
        "<!ELEMENT ectd:study (study-identifier,study-document)>\n"
        "<!ATTLIST ectd:study xmlns:ectd CDATA #IMPLIED dtd-version CDATA #REQUIRED>\n"
        "<!ELEMENT study-identifier (title,study-id)>\n"
        "<!ELEMENT title (#PCDATA)>\n"
        "<!ELEMENT study-id (#PCDATA)>\n"
        "<!ELEMENT study-document EMPTY>\n",
        encoding="utf-8",
    )
    return path


def _package(root: Path, *, leaf_version="STF Version 2.2", stf_body=None):
    sequence = root / "0001"
    stf_folder = sequence / "m5" / "study"
    stf_folder.mkdir(parents=True)
    body = stf_body or (
        "<study-identifier><title>Study title</title><study-id>ABC-123</study-id></study-identifier>"
        "<study-document/>"
    )
    stf = stf_folder / "stf-abc-123.xml"
    stf.write_text(
        '<ectd:study xmlns:ectd="http://www.ich.org/ectd" dtd-version="2.2">'
        + body + "</ectd:study>",
        encoding="utf-8",
    )
    (sequence / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}"><leaf version="{leaf_version}" '
        'xlink:href="m5/study/stf-abc-123.xml"/></ectd>',
        encoding="utf-8",
    )
    return stf


def test_stf_dtd_validation_finds_conventionally_named_stf_and_accepts_structure(tmp_path):
    _package(tmp_path)
    dtd = _stf_dtd(tmp_path / "ich-stf-v2-2.dtd")

    findings = validate_stf_documents(tmp_path, dtd)

    assert not [item for item in findings if item.rule_id == "DTD-002"]
    assert any(item.rule_id == "STF-DTD-004" for item in findings)


def test_stf_dtd_validation_reports_invalid_study_structure(tmp_path):
    _package(
        tmp_path,
        stf_body="<study-identifier><study-id>ABC-123</study-id></study-identifier><study-document/>",
    )
    dtd = _stf_dtd(tmp_path / "ich-stf-v2-2.dtd")

    findings = validate_stf_documents(tmp_path, dtd)

    assert any(item.rule_id == "DTD-002" for item in findings)


def test_stf_leaf_version_is_compared_with_stf_document_version(tmp_path):
    _package(tmp_path, leaf_version="STF Version 2.1")
    dtd = _stf_dtd(tmp_path / "ich-stf-v2-2.dtd")

    findings = validate_stf_documents(tmp_path, dtd)

    assert any(item.rule_id == "STF-DTD-007" for item in findings)


def test_non_stf_xml_is_not_misclassified_and_absence_is_informational(tmp_path):
    sequence = tmp_path / "0001"
    sequence.mkdir()
    (sequence / "index.xml").write_text("<ectd/>", encoding="utf-8")
    (sequence / "ordinary.xml").write_text("<ordinary/>", encoding="utf-8")
    dtd = _stf_dtd(tmp_path / "ich-stf-v2-2.dtd")

    findings = validate_stf_documents(tmp_path, dtd)

    assert any(item.rule_id == "STF-DTD-005" for item in findings)
    assert not [item for item in findings if item.rule_id == "DTD-002"]


def test_stf_dtd_validation_does_not_follow_symlinked_files(tmp_path):
    sequence = tmp_path / "0001"
    sequence.mkdir()
    outside = tmp_path.parent / "outside-stf.xml"
    outside.write_text("<ectd:study/>", encoding="utf-8")
    (sequence / "stf-outside.xml").symlink_to(outside)
    dtd = _stf_dtd(tmp_path / "ich-stf-v2-2.dtd")

    findings = validate_stf_documents(tmp_path, dtd)

    assert any(item.rule_id == "STF-DTD-005" for item in findings)


def test_generic_validation_runs_selected_stf_dtd(tmp_path):
    _package(
        tmp_path,
        stf_body="<study-identifier><study-id>ABC-123</study-id></study-identifier><study-document/>",
    )
    dtd = _stf_dtd(tmp_path / "ich-stf-v2-2.dtd")

    findings = validate_submission(tmp_path, stf_dtd_path=dtd)

    assert any(item.rule_id == "DTD-002" for item in findings)
