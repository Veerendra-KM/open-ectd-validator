from pathlib import Path

import yaml


def test_ich_v4_package_manifest_tracks_current_ich_versions():
    path = Path(__file__).resolve().parents[1] / "profiles" / "ectd_v4_0_package_manifest.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    resources = {item["id"]: item for item in payload["manifest"]["resources"]}

    assert resources["ICH-V4-IG"]["version"] == "1.7"
    assert resources["ICH-V4-CV-PACKAGE"]["version"] == "1.0.3"
    assert resources["ICH-V4-CODE-LIST"]["version"] == "7.0"
    assert resources["FDA-V4-REGIONAL-IG"]["version"] == "1.9"
    assert resources["FDA-V4-REGIONAL-CV"]["version"] == "1.2"
    assert resources["EMA-V4-REGIONAL-IG"]["version"] == "draft 1.3"
    assert resources["EMA-V4-REGIONAL-CV"]["version"] == "4"
    assert resources["EMA-V4-VALIDATION"]["version"] == "1.1 final"
    assert "coreschemas" in resources["ICH-V4-SCHEMAS"]["required_directories"]


def test_ich_v17_uploaded_package_verification_is_recorded():
    path = Path(__file__).resolve().parents[1] / "profiles" / "ectd_v4_0_package_manifest.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    verification = payload["verification"]

    assert verification["uploaded_archive_sha256"] == "37c35e3bcd72f2cc69b603794bb2add48cf53d65e71ca4c87bf400848999e13f"
    assert verification["implementation_guide_pdf_sha256"] == "b9f45a539084224c5be9a14bdfac4d251e0a7a5af999542380927221dbcb2d18"
    assert verification["schema_inventory"]["xsd_count"] == 21
    assert verification["schema_inventory"]["message_entry_point"] == "multicacheschemas/PORP_IN000001UV.xsd"
    assert verification["schema_inventory"]["compilation"] == "passed"
