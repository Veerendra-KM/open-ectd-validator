from pathlib import Path

import yaml


def test_fda_v3_package_manifest_has_versioned_primary_resources():
    manifest_path = (
        Path(__file__).resolve().parents[1]
        / "profiles"
        / "fda_ectd_3_2_2_package_manifest.yaml"
    )
    payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest = payload["manifest"]
    resources = {item["id"]: item for item in manifest["resources"]}

    assert manifest["checked_on"] == "2026-12-12"
    assert resources["ICH-ECTD-BACKBONE-SPEC"]["version"] == "3.2.2"
    assert resources["ICH-ECTD-BACKBONE-DTD"]["version"] == "3.2"
    assert resources["ICH-STF-SPEC"]["version"] == "2.6.1"
    assert resources["ICH-STF-DTD"]["version"] == "2.2"
    assert resources["FDA-VALIDATION-CRITERIA"]["version"] == "4.7"
    assert resources["FDA-US-REGIONAL-DTD"]["version"] == "3.3"
    assert resources["FDA-REGIONAL-M1"]["version"] == "2.6"
    assert resources["FDA-VALID-VALUES"]["version"] == "6.0"
    assert resources["FDA-FILE-FORMAT-SPEC"]["version"] == "9.3"
    assert resources["FDA-PDF-SPEC"]["version"] == "4.1"
    assert resources["FDA-CTOC"]["version"] == "2.3.5"


def test_published_package_checksums_are_well_formed():
    manifest_path = (
        Path(__file__).resolve().parents[1]
        / "profiles"
        / "fda_ectd_3_2_2_package_manifest.yaml"
    )
    payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    for resource in payload["manifest"]["resources"]:
        if "md5" in resource:
            assert len(resource["md5"]) == 32
            int(resource["md5"], 16)
