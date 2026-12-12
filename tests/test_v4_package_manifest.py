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
