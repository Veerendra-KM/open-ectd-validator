from pathlib import Path

import pytest

from open_ectd_validator.scanner import scan_submission


def test_scan_submission_finds_files_and_xml(tmp_path: Path) -> None:
    (tmp_path / "m1").mkdir()
    (tmp_path / "m1" / "index.xml").write_text("<root/>", encoding="utf-8")
    (tmp_path / "document.pdf").write_bytes(b"%PDF-test")

    inventory = scan_submission(tmp_path)

    assert len(inventory.files) == 2
    assert len(inventory.xml_files) == 1
    assert inventory.xml_files[0].name == "index.xml"


def test_scan_submission_rejects_missing_folder(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        scan_submission(tmp_path / "missing")


def test_scan_submission_rejects_file_path(tmp_path: Path) -> None:
    file_path = tmp_path / "not-a-folder.txt"
    file_path.write_text("test", encoding="utf-8")

    with pytest.raises(NotADirectoryError):
        scan_submission(file_path)
