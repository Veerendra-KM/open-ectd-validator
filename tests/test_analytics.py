from open_ectd_validator.analytics import build_quality_analytics, locate_finding


def test_locates_sequence_and_module_in_common_ectd_paths():
    assert locate_finding("0003/m1/us/regional.xml") == {"sequence": "0003", "module": "M1"}
    assert locate_finding("0004/32-body/m3/32s/32s1.xml") == {"sequence": "0004", "module": "M3"}
    assert locate_finding("0004/5.3.3.5/dataset.csv") == {"sequence": "0004", "module": "M5.3"}


def test_unassigned_path_is_not_guessed():
    assert locate_finding("misc/file.xml") == {"sequence": "Unassigned", "module": "Unassigned"}


def test_analytics_counts_module_sequence_and_severity():
    findings = [
        {"path": "0001/m1/a.xml", "severity": "ERROR"},
        {"path": "0001/m1/b.xml", "severity": "WARNING"},
        {"path": "0002/m3/c.xml", "severity": "ERROR"},
    ]
    result = build_quality_analytics(findings)
    assert result["by_module"] == [{"module": "M1", "count": 2}, {"module": "M3", "count": 1}]
    assert result["by_sequence"] == [{"sequence": "0001", "count": 2}, {"sequence": "0002", "count": 1}]
    assert result["by_severity"] == [{"severity": "ERROR", "count": 2}, {"severity": "WARNING", "count": 1}]
