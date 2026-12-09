# Open eCTD Validator

An independent, offline-first desktop application for inspecting eCTD submission packages and running transparent, profile-driven checks.

> **Project status:** version 0.2.0 development milestone. This project is not affiliated with or endorsed by Lorenz Life Sciences, FDA, EMA, Health Canada, or any other regulator. It does not claim parity with commercial validation products or complete regulatory validation coverage.

## Current capabilities

- Select a submission folder in a PySide6 desktop interface.
- Inventory files and directories without modifying the submission.
- Identify XML documents and report malformed or unreadable XML.
- Optionally validate one explicitly selected XML document against a locally selected XSD.
- Inspect eCTD `index.xml` files for local leaf references that are missing or resolve outside the submission package.
- Display findings with rule ID, severity, affected path, and remediation guidance.

## Important XSD note

The user selects both the XML document and its XSD on their own computer. The application does not download schemas automatically and does not send submission content over the network. Local schema imports/includes can be resolved relative to the selected XSD, subject to the local XML parser's security settings.

A generic XSD check is not the same as an eCTD regional validation profile. The schema must match the document type, eCTD version, and region being assessed. This application does not bundle proprietary schemas or assert that a user-selected schema is an official current profile.

## Current rule IDs

| Rule ID | Meaning |
| --- | --- |
| XML-WF-001 | XML is malformed or cannot be read |
| XSD-000 | XSD selected but no XML target selected, so schema check was skipped |
| XSD-001 | Selected XSD cannot be loaded |
| XSD-002 | Selected XML does not satisfy the selected XSD |
| XSD-003 | Selected XML target is outside the submission folder |
| REF-001 | A local leaf href points to a missing file |
| REF-002 | A leaf href resolves outside the submission root |
| PKG-001 | Selected folder contains no files |

Remote URI references are not checked. References are resolved relative to the folder containing the relevant `index.xml`; relative references that remain within the overall submission root are allowed, including references to earlier sequences. The current check is a basic file-presence check, not a complete lifecycle or cross-sequence validation engine.

## Technology

- Python 3.11+
- PySide6 desktop interface
- lxml for XML parsing and XSD validation
- pytest for automated tests

## Quick start

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -e ".[dev]"
python -m open_ectd_validator
```

Run tests:

```bash
pytest
```

## Development status

Implemented in the current development scaffold:
- [x] Python package and desktop interface
- [x] Submission folder inventory
- [x] XML well-formedness checks
- [x] User-selected local XSD validation for a selected XML file
- [x] Basic local eCTD leaf reference checks
- [x] Unit tests for implemented checks

Not yet implemented:
- [ ] Full eCTD v3.2.2 / v4.0 structural and lifecycle validation
- [ ] Region-specific FDA, EU, Health Canada and other profiles
- [ ] Checksum verification
- [ ] PDF readability and metadata checks
- [ ] HTML, CSV and PDF report export
- [ ] Windows installer and offline installation tests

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

ICH's v3.2.2 specification describes the XML backbone and its linked content files; the FDA publishes version- and region-specific implementation resources. Always confirm the applicable current regional specifications before building or relying on a profile.

## Contributing

Issues and pull requests are welcome. Please include a small, synthetic test fixture when reporting a parsing or validation defect.

## License

MIT. See [LICENSE](LICENSE).
