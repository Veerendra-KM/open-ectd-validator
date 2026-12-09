# Open eCTD Validator

An independent, offline-first desktop application for inspecting eCTD submission packages and running transparent, profile-driven checks.

> **Project status:** version 0.4.0 development milestone. This project is not affiliated with or endorsed by Lorenz Life Sciences, FDA, EMA, Health Canada, or any other regulator. It does not claim parity with commercial validation products or complete regulatory validation coverage.

## Current capabilities

- Select a submission folder in a PySide6 desktop interface.
- Inventory files and directories without modifying the submission.
- Identify XML documents and report malformed or unreadable XML.
- Optionally validate one explicitly selected XML document against a locally selected XSD.
- Inspect eCTD `index.xml` files for missing local leaf targets and references escaping the package root.
- Recognize four-digit sequence folders directly under the selected root and check for each sequence's `index.xml`.
- Verify `index-md5.txt` against its sequence's `index.xml` when the checksum file contains one recognizable MD5 value.
- Detect duplicate leaf IDs within an individual sequence index.
- Report sequence-number gaps as informational findings.
- Display findings with rule ID, severity, affected path, and remediation guidance.
- Optionally run an independent FDA criterion 2 pre-check for us-regional.xml in each detected sequence folder (US eCTD v3.2.2 / Regional DTD 3.3).

## Version 0.3 rule IDs

| Rule ID | Meaning |
| --- | --- |
| XML-WF-001 | XML is malformed or cannot be read |
| XSD-000 | XSD selected but no XML target selected |
| XSD-001 | Selected XSD cannot be loaded |
| XSD-002 | Selected XML does not satisfy selected XSD |
| XSD-003 | Selected XML target is outside submission folder |
| REF-001 | Local leaf href points to a missing file |
| REF-002 | Leaf href resolves outside submission root |
| SEQ-000 | No four-digit sequence folders detected directly under selected root |
| SEQ-001 | Detected sequence folder has no index.xml |
| SEQ-002 | Sequence numbering has a gap (informational) |
| MD5-000 | No index-md5.txt found (informational) |
| MD5-001 | Checksum file exists but index.xml is missing |
| MD5-002 | Checksum file is unreadable or has an unrecognized format |
| MD5-003 | Calculated index.xml MD5 does not match checksum file |
| LIFE-001 | Duplicate leaf ID within a sequence index |
| PKG-001 | Selected folder contains no files |
| FDA-CRIT-0002 | FDA criterion 2 pre-check: missing us-regional.xml in a detected sequence (opt-in) |

## Checksum scope and limitations

The current checksum check is deliberately narrow: it computes the MD5 digest of the bytes in a sequence's `index.xml` and compares it with the single 32-character hexadecimal token found in `index-md5.txt`. If the file has a different layout, it is not guessed; a warning is emitted for manual review.

MD5 is used here only as a legacy file-integrity comparison where a submission workflow expects it. It is not a secure modern cryptographic hash and must not be used for security or authenticity decisions.

The presence or absence of `index-md5.txt` is not treated as a universal regulatory requirement by this generic tool. Confirm the applicable eCTD version and regional technical specification.

## Sequence and lifecycle scope

The current sequence inspection recognizes four-digit folders directly beneath the selected root. It checks for `index.xml`, reports numbering gaps informationally, and detects duplicate non-empty leaf IDs within each sequence's index. It does not yet validate the full eCTD lifecycle, operation attributes, document replacement relationships, sequence history, or regional sequence rules.

Leaf references are resolved relative to the sequence folder containing the index. Remote URI references are not checked. References that remain inside the selected submission root are permitted, including relative paths to earlier sequences.

## Validation profiles

Version 0.4.0 introduces a YAML profile catalogue and a safe profile loader.
The initial FDA profile is at `profiles/fda_ectd_3_2_2.yaml`. It records the
authority, eCTD and Regional Module 1 versions, source-document versions,
and the implementation status of each catalogued rule.

Rule statuses are explicit:

- `implemented_generic`: a generic application check exists; this is not by
  itself a claim that an FDA validation criterion has been implemented.
- `planned`: identified for future development.
- `not_implemented`: known scope, not yet automated.
- `reference_only`: retained as supporting reference information.

The profile loader validates required metadata, unique rule IDs, status values,
and source references. The FDA criterion 2 presence check is executable as an
explicit opt-in pre-check in the desktop application. It checks only for the
file's presence, not its XML validity, DTD conformance, or metadata. FDA's
criteria document states that error codes 2 through 7 are not validated by a
commercial off-the-shelf product; this independent implementation must not be
presented as an FDA-certified result. Other FDA-specific rules remain planned
or not implemented. The FDA eCTD validation criteria reference is version 4.7
(updated 2026-10-16).

## Quick start

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -e ".[dev]"
python -m open_ectd_validator
pytest
```

## Not yet implemented

- Full eCTD v3.2.2 / v4.0 structural and lifecycle validation
- FDA criterion 2 pre-check is limited to file presence; XML/DTD validation and the remaining FDA, EU, Health Canada and other regional rules are not implemented
- Broader checksum coverage and authoritative format-specific checksum parsing
- PDF readability and metadata checks
- HTML, CSV and PDF report export
- Windows installer and offline installation tests

## Safety and scope

- Test with copies of submissions until the application has been validated for your workflow.
- Do not treat its output as a substitute for the applicable authority's current technical specifications or a qualified regulatory publishing review.
- Never upload confidential or patient-identifiable submission content to public issues.
- No network access is required by the current validation engine.

## Reference specifications

- [ICH eCTD v3.2.2 specification and related files](https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v3-2-2-specification-and-related-files/)
- [ICH eCTD v4.0 implementation package](https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v4-0/)
- [FDA eCTD v3.2.2 and Regional Module 1 standards](https://www.fda.gov/drugs/electronic-regulatory-submission-and-review/ectd-submission-standards-ectd-v322-and-regional-m1)
- [FDA eCTD v4.0 and Regional Module 1 standards](https://www.fda.gov/drugs/electronic-regulatory-submission-and-review/ectd-submission-standards-ectd-v40-and-regional-m1)

Always confirm the applicable current regional specifications before building or relying on a profile.

## License

MIT. See [LICENSE](LICENSE).
