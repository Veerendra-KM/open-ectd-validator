from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from open_ectd_validator.v4.ich_cv_package import (
    EXPECTED_CODE_LISTS,
    load_ich_cv_package,
    validate_ich_cv_message,
)
from open_ectd_validator.v4.rule_engine import validate_v4_ich_rules


OIDS = {
    "ich-context-of-use": "2.16.840.1.113883.3.989.2.2.1.1.6",
    "ich-context-of-use-status": "na",
    "ich-document": "2.16.840.1.113883.3.989.2.2.1.3.4",
    "ich-duration": "2.16.840.1.113883.3.989.2.2.1.4.2",
    "ich-keyword-definition-type": "2.16.840.1.113883.3.989.2.2.1.5.4",
    "ich-route-of-administration-for-non-clinical-study": "2.16.840.1.113883.3.989.2.2.1.6.2",
    "ich-species-for-non-clinical-study": "2.16.840.1.113883.3.989.2.2.1.7.2",
    "ich-type-of-control": "2.16.840.1.113883.3.989.2.2.1.10.2",
    "ich-study-group-order": "2.16.840.1.113883.3.989.2.2.1.12.2",
    "ich-xml-types": "na",
}


def _genericode(short_name: str, oid: str) -> bytes:
    code = "known"
    retired = "retired"
    return f'''<CodeList xmlns="http://docs.oasis-open.org/codelist/ns/genericode/1.0/">
      <Identification>
        <ShortName>{short_name}</ShortName><Version>2</Version>
        <CanonicalVersionUri>{oid}</CanonicalVersionUri>
      </Identification>
      <ColumnSet>
        <Column Id="code"/><Column Id="description"/><Column Id="status"/>
      </ColumnSet>
      <SimpleCodeList>
        <Row>
          <Value ColumnRef="code"><SimpleValue>{code}</SimpleValue></Value>
          <Value ColumnRef="description"><SimpleValue>Known</SimpleValue></Value>
          <Value ColumnRef="status"><SimpleValue>Active</SimpleValue></Value>
        </Row>
        <Row>
          <Value ColumnRef="code"><SimpleValue>{retired}</SimpleValue></Value>
          <Value ColumnRef="description"><SimpleValue>Retired</SimpleValue></Value>
          <Value ColumnRef="status"><SimpleValue>Retired</SimpleValue></Value>
        </Row>
      </SimpleCodeList>
    </CodeList>'''.encode()


def _package(tmp_path: Path) -> Path:
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w", zipfile.ZIP_DEFLATED) as z:
        for index, (name, oid) in enumerate(OIDS.items()):
            z.writestr(f"Genericode/{index:02d}-{name}.xml", _genericode(name, oid))
    target = tmp_path / "ich-cv.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("package/ICH_eCTDv4_0_CV_v7.xlsx", b"workbook-placeholder")
        z.writestr("package/Genericode.zip", nested.getvalue())
        z.writestr("package/ReadMe_eCTD v4_0_CV_Package_v1.0.3.pdf", b"readme-placeholder")
    return target


def test_imports_all_ich_vocabulary_lists_and_preserves_status(tmp_path: Path) -> None:
    package = load_ich_cv_package(str(_package(tmp_path)))

    assert {item.vocabulary_id for item in package.vocabularies} == EXPECTED_CODE_LISTS
    assert package.package_version == "1.0.3"
    assert package.workbook_version == "7.0"
    assert len(package.package_sha256) == 64
    assert len(package.by_oid) == 8
    retired = package.registry.validate("ich-context-of-use", "retired", "2")
    assert retired is not None
    assert "Retired" in retired.message


def test_ich_message_checks_context_keyword_definition_and_active_status(tmp_path: Path) -> None:
    package = load_ich_cv_package(str(_package(tmp_path)))
    xml = etree.fromstring(f'''<message>
      <submissionUnit>
        <component>
          <contextOfUse>
            <code code="unknown" codeSystem="{OIDS["ich-context-of-use"]}"/>
            <statusCode code="active"/>
          </contextOfUse>
        </component>
        <componentOf><submission><componentOf><application>
          <referencedBy><keywordDefinition>
            <code code="unknown-type" codeSystem="{OIDS["ich-keyword-definition-type"]}"/>
            <value><item><code code="unknown-value" codeSystem="{OIDS["ich-document"]}"/></item></value>
          </keywordDefinition></referencedBy>
        </application></componentOf></submission></componentOf>
      </submissionUnit>
    </message>''')

    findings = validate_ich_cv_message(xml, package)
    assert {item.rule_id for item in findings} >= {
        "eCTD4-075", "eCTD4-053", "eCTD4-055"
    }


def test_ich_message_flags_retired_code_and_wrong_field_oid(tmp_path: Path) -> None:
    package = load_ich_cv_package(str(_package(tmp_path)))
    xml = etree.fromstring(f'''<message><submissionUnit><component><contextOfUse>
      <code code="retired" codeSystem="{OIDS["ich-context-of-use"]}"/>
      <statusCode code="active"/>
    </contextOfUse></component></submissionUnit></message>''')
    findings = validate_ich_cv_message(xml, package)
    assert any(item.rule_id == "eCTD4-079" for item in findings)

    wrong_oid_xml = etree.fromstring(f'''<message><submissionUnit><component><contextOfUse>
      <code code="known" codeSystem="{OIDS["ich-document"]}"/>
    </contextOfUse></component></submissionUnit></message>''')
    wrong_oid_findings = validate_ich_cv_message(wrong_oid_xml, package)
    assert any(item.rule_id == "eCTD4-081" for item in wrong_oid_findings)

    unknown_oid_xml = etree.fromstring('''<message><submissionUnit><component><contextOfUse>
      <code code="known" codeSystem="1.2.3.4"/>
    </contextOfUse></component></submissionUnit></message>''')
    unknown_oid_findings = validate_ich_cv_message(unknown_oid_xml, package)
    assert not any(item.rule_id == "eCTD4-081" for item in unknown_oid_findings)



def test_study_group_order_oid_requires_study_id_title_keyword(tmp_path: Path) -> None:
    package = load_ich_cv_package(str(_package(tmp_path)))
    study_oid = OIDS["ich-study-group-order"]
    keyword_oid = OIDS["ich-keyword-definition-type"]
    without_keyword = etree.fromstring(f'''<message><submissionUnit><component><contextOfUse>
      <code code="known" codeSystem="{study_oid}"/>
    </contextOfUse></component></submissionUnit></message>''')
    assert any(item.rule_id == "eCTD4-081" for item in validate_ich_cv_message(without_keyword, package))

    with_keyword = etree.fromstring(f'''<message><submissionUnit>
      <component><contextOfUse><code code="known" codeSystem="{study_oid}"/></contextOfUse></component>
      <componentOf1><submission><componentOf><application><referencedBy><keywordDefinition>
        <code code="ich_keyword_type_8" codeSystem="{keyword_oid}"/>
      </keywordDefinition></referencedBy></application></componentOf></submission></componentOf1>
    </submissionUnit></message>''')
    assert not any(item.rule_id == "eCTD4-081" for item in validate_ich_cv_message(with_keyword, package))

def test_official_ich_cv_v103_package_when_configured() -> None:
    package_path = os.environ.get("OPEN_ECTD_ICH_V4_CV_PACKAGE")
    if not package_path:
        pytest.skip("Official ICH CV v1.0.3 package is not mounted in this CI environment.")
    package = load_ich_cv_package(package_path)
    assert package.package_version == "1.0.3"
    assert package.workbook_version == "7.0"
    assert len(package.vocabularies) == 10


def test_rule_engine_executes_ich_cv_checks_when_package_is_supplied(tmp_path: Path) -> None:
    package_path = _package(tmp_path)
    message = tmp_path / "submissionunit.xml"
    message.write_text(f'''<message><submissionUnit>
      <component><contextOfUse>
        <code code="unknown" codeSystem="{OIDS["ich-context-of-use"]}"/>
        <statusCode code="active"/>
      </contextOfUse></component>
    </submissionUnit></message>''', encoding="utf-8")

    result = validate_v4_ich_rules(
        message,
        target_implementation_guide_version="1.7",
        cv_package_file=package_path,
    )

    assert result.cv_package_version == "1.0.3"
    assert len(result.cv_package_sha256 or "") == 64
    assert "eCTD4-075" in result.executed_rule_ids
    assert "eCTD4-075" not in result.skipped_rule_ids
    assert any(item.rule_id == "eCTD4-075" for item in result.findings)
