# Open eCTD Validator

An independent, offline-first desktop application for inspecting eCTD submission packages and running transparent, profile-driven checks.

> **Project status:** early development. This project is not affiliated with or endorsed by Lorenz Life Sciences, FDA, EMA, Health Canada, or any other regulator. It does not claim parity with commercial validation products or complete regulatory validation coverage.

## Goals

- Keep submission content on the user's computer during validation.
- Explain every finding with a stable rule ID, severity, affected path, and remediation guidance.
- Separate validation logic from jurisdiction-specific profiles.
- Use public specifications and schemas that may lawfully be redistributed, or schemas supplied by the user.
- Make implemented, partial, and unsupported checks explicit.

## Planned capabilities

1. Inspect submission folders and sequence structure.
2. Parse XML and report malformed documents.
3. Validate XML against a locally available, legally distributable or user-supplied XSD.
4. Check referenced files, duplicate leaf IDs, and broken references.
5. Verify file checksums where supported.
6. Run profile-based filename, path, PDF, and lifecycle checks.
7. Export HTML, CSV, and PDF reports.

## Technology

- Python 3.11+
- PySide6 desktop interface
- lxml for XML parsing and XSD validation
- PyYAML for validation profiles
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

## Development status

The initial scaffold currently provides a folder scanner and basic XML well-formedness checks. Regulatory rule profiles, full eCTD lifecycle validation, PDF inspection, and report export are planned work, not yet implemented.

## Safety and scope

- Run this tool on copies of submissions until it has been validated for your workflow.
- Do not treat its output as a substitute for the applicable authority's current technical specifications or a qualified regulatory publishing review.
- No proprietary validation rules, licensed schemas, or commercial software code are included.
- Network access is not required by the current validation engine.

## Roadmap

- [x] Initial Python package and folder inspection
- [x] Basic XML well-formedness checks
- [ ] XSD validation with local schema selection
- [ ] eCTD structure and lifecycle checks
- [ ] Jurisdiction-specific public rule profiles
- [ ] HTML and CSV reports
- [ ] Windows packaging and offline installation tests

## Contributing

Issues and pull requests are welcome. Please include a small, synthetic test fixture when reporting a parsing or validation defect. Never upload confidential or patient-identifiable submission content.

## License

MIT. See [LICENSE](LICENSE).
