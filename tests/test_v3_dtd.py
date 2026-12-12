from pathlib import Path

from open_ectd_validator.validator import validate_submission, validate_v3_index_dtd

XLINK = "http://www.w3.org/1999/xlink"


def _dtd(path: Path):
    path.write_text(
        "<!ELEMENT ectd (leaf*)>\n"
        "<!ATTLIST ectd xmlns:xlink CDATA #IMPLIED>\n"
        "<!ELEMENT leaf EMPTY>\n"
        "<!ATTLIST leaf ID ID #REQUIRED>\n"
        "<!ATTLIST leaf title CDATA #REQUIRED>\n"
        "<!ATTLIST leaf operation (New|Replace|Append|Delete) #IMPLIED>\n"
        "<!ATTLIST leaf xlink:href CDATA #REQUIRED>\n",
        encoding="utf-8",
    )
    return path


def _index(folder: Path, content: str):
    folder.mkdir(parents=True)
    (folder / "index.xml").write_text(
        f'<ectd xmlns:xlink="{XLINK}">{content}</ectd>', encoding="utf-8"
    )


def test_local_ich_dtd_validates_all_sequence_indexes(tmp_path):
    _index(tmp_path / "0000",
           '<leaf ID="a" title="A" operation="New" xlink:href="a.pdf"/>')
    _index(tmp_path / "0001",
           '<leaf ID="b" title="B" operation="New" xlink:href="b.pdf"/>')
    dtd = _dtd(tmp_path / "ich-ectd.dtd")
    findings = validate_v3_index_dtd(tmp_path, dtd)
    assert not [item for item in findings if item.rule_id == "DTD-002"]
    assert len([item for item in findings if item.rule_id == "V3-DTD-003"]) == 1


def test_local_ich_dtd_reports_invalid_index_structure(tmp_path):
    _index(tmp_path / "0000", '<leaf title="Missing ID" xlink:href="a.pdf"/>')
    dtd = _dtd(tmp_path / "ich-ectd.dtd")
    findings = validate_v3_index_dtd(tmp_path, dtd)
    assert any(item.rule_id == "DTD-002" for item in findings)


def test_local_ich_dtd_reports_published_checksum_match_or_mismatch(tmp_path):
    _index(tmp_path / "0000", "")
    dtd = _dtd(tmp_path / "ich-ectd.dtd")
    findings = validate_v3_index_dtd(tmp_path, dtd)
    provenance = [item for item in findings if item.rule_id in {"V3-DTD-003", "V3-DTD-004"}]
    assert len(provenance) == 1
    assert provenance[0].rule_id == "V3-DTD-003"


def test_generic_validation_runs_selected_ich_dtd(tmp_path):
    _index(tmp_path / "0000", '<leaf ID="a" title="A" xlink:href="a.pdf"/>')
    dtd = _dtd(tmp_path / "ich-ectd.dtd")
    findings = validate_submission(tmp_path, v3_dtd_path=dtd)
    assert any(item.rule_id == "DTD-002" for item in findings)


def test_v4_profile_does_not_run_v3_dtd(tmp_path):
    _index(tmp_path / "0000", '<leaf ID="a" title="A" xlink:href="a.pdf"/>')
    dtd = _dtd(tmp_path / "ich-ectd.dtd")
    profile = Path(__file__).resolve().parents[1] / "profiles" / "eu_ectd_4_0.yaml"
    findings = validate_submission(tmp_path, v3_dtd_path=dtd, profile_path=profile)
    assert not [item for item in findings if item.rule_id.startswith("V3-DTD-")]
    assert not [item for item in findings if item.rule_id == "DTD-002"]


def test_local_dtd_loader_rejects_network_external_module(tmp_path):
    _index(tmp_path / "0000", "")
    dtd = tmp_path / "remote.dtd"
    dtd.write_text(
        '<!ENTITY % remote SYSTEM "https://example.invalid/remote.mod">\\n'
        '%remote;\\n',
        encoding="utf-8",
    )
    findings = validate_v3_index_dtd(tmp_path, dtd)
    assert any(item.rule_id == "DTD-001" for item in findings)
