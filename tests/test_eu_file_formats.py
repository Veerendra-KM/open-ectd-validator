from pathlib import Path
from open_ectd_validator.eu_file_formats import allowed_eu_locations, validate_eu_file_format

def test_eu_pdf_is_accepted_in_all_modules():
    for location in ("M1", "M2", "M3", "M4", "M5"):
        assert validate_eu_file_format(Path("document.pdf"), location) is None

def test_eu_images_are_limited_to_mockup_and_specimen_locations():
    assert validate_eu_file_format("mockup.png", "M1.3.2") is None
    assert validate_eu_file_format("specimen.jpg", "M1.3.3") is None
    finding = validate_eu_file_format("dataset.png", "M5")
    assert finding is not None and finding.rule_id == "EU-FMT-PRE-001"
    assert finding.severity == "WARNING"

def test_eu_xml_xsd_and_xsl_locations_are_distinct():
    assert validate_eu_file_format("form.xml", "M1.2") is None
    assert validate_eu_file_format("dataset.xsd", "M5") is None
    assert validate_eu_file_format("style.xsl", "UTIL_STYLE") is None
    assert validate_eu_file_format("backbone.xml", "M2") is not None
    assert validate_eu_file_format("schema.xsd", "M1") is not None

def test_eu_special_data_formats_have_narrow_locations():
    assert validate_eu_file_format("pk.csv", "M5.3.3.5") is None
    assert validate_eu_file_format("transport.xpt", "M3") is None
    assert validate_eu_file_format("dataset.xlsx", "M5") is None
    assert validate_eu_file_format("dataset.xlsx", "M2") is not None

def test_unknown_extension_is_reported_and_matrix_is_queryable():
    assert validate_eu_file_format("unknown.bin", "M5") is not None
    assert "M1.3.2" in allowed_eu_locations(".png")
    assert allowed_eu_locations(".not-listed") == frozenset()
