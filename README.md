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
- Display findings with rule ID, severity, affected path, parser line/column where available, diagnostic category, source context, technical detail, and remediation guidance.
- Summarize each run by total findings, errors, warnings, informational findings, and triggered rule IDs.
- Export a self-contained HTML report for review/printing, UTF-8 CSV findings for spreadsheet triage, and structured JSON for downstream analytics.
- Optionally run an independent FDA criterion 2 pre-check for `us-regional.xml` in each detected sequence folder (US eCTD v3.2.2 / Regional DTD 3.3).
- Optionally run an EU M1 v3.1.1 pre-check for `eu-regional.xml` in each detected sequence folder and validate it against a user-selected local EU regional DTD, including relative companion modules.

## eCTD v3.2.2 structural and lifecycle pre-checks

The generic v3.2.2 validation path now adds independent checks for:
- The sequence index document root being an `ectd` element.
- Leaf identifiers, `xlink:href`, and title presence.
- Supported lifecycle operation values (New, Replace, Append, Delete).
- A `New` leaf carrying an extraneous `modified-file` reference.
- Replace, Append and Delete leaves missing a `modified-file` reference.
- Cross-sequence modified-file resolution, ambiguous document lineage, duplicate active references, and missing referenced document files through the sequence-history engine.

These checks run automatically for generic/v3.2.2 validation and are deliberately not applied to a selected v4.0 profile. Missing operation is treated as New for lifecycle reconstruction. Unresolved references are not guessed. Findings identify independent pre-checks, not a claim of full ICH or regional conformance.

**Important boundary:** this is an incremental structural/lifecycle layer, not complete eCTD v3.2.2 validation. It does not replace validation against the authoritative ICH v3.2.2 DTD and companion modules, and it does not yet cover every technical specification requirement, file-format restriction, checksum convention, or regional criterion. A user-supplied schema/DTD is only as authoritative and version-matched as the package selected by the user.

### Local ICH eCTD v3.2.2 DTD validation

The desktop application can select a local ICH eCTD v3.2.2 DTD and validate every detected sequence `index.xml` against it. Keep the DTD and all referenced companion modules in their expected relative locations. No DTD package is downloaded automatically, so the workflow remains offline and the operator controls package provenance.

The selected DTD's MD5 is compared with the checksum published on the [official ICH eCTD v3.2.2 specification page](https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v3-2-2-specification-and-related-files/) (`1d6f631cc6b6357f0f4fe378e5f79a27`). A mismatch is a provenance warning, not an automatic declaration that the DTD is invalid; verify the selected release and package. A matching digest confirms only that the selected DTD file matches that published digest. It does not establish that every regional module, validation rule, or companion resource is current.

The loader preflights external DTD references, permits companion files only when they are local to the selected DTD package directory tree, and disables network resolution. Missing, remote or out-of-package external modules prevent DTD validation and are reported as setup errors. Select the DTD from an extracted, trusted package with its companion modules intact.

This DTD validation is opt-in. It is distinct from FDA's US Regional DTD 3.3 and the EU regional DTD, which validate separate Module 1 structures. It does not implement all technical conformance guidance or regional criteria.

## Error identification and triage

Each report finding receives a deterministic diagnostic fingerprint derived from its rule ID, normalized path, parser coordinates, message, and technical detail. Existing validator categories are retained; other findings receive a broad category inferred from the rule family. Reports include category distribution and exact-duplicate summaries. Duplicate grouping is conservative and requires matching diagnostic signatures. Every occurrence remains in the detailed findings and CSV/JSON exports. A duplicate group is not a root-cause assertion. The current engine does not infer causal relationships between separate findings. Reviewer dispositions, comments, and resolution states are managed separately in the reviewer workflow below.

## Reviewer decisions and quality management

Reviewer decisions are stored in a versioned JSON sidecar under the submission folder's parent directory, not inside the selected submission package. Each decision is keyed to the diagnostic fingerprint and supports **Open**, **In Review**, **Resolved**, and **Accepted**, with reviewer name, comment, resolution note, and UTC timestamps. The validator's finding objects are not modified; reviewer metadata is attached only to report copies. Keep the sidecar with the related submission workspace if review history must be retained.

The desktop application provides **Manage reviewer decisions** and **Compare with previous JSON report**. The comparison classifies findings as new, persistent, or absent from the later run. An absent finding is described as *not reproduced*, not automatically confirmed as corrected or regulatorily accepted. Finding fingerprints depend on diagnostic details, so materially changed messages or coordinates can produce a new fingerprint.

JSON reports include quality analytics by CTD top-level module and four-digit sequence, including a sequence/module matrix and severity counts. Module and sequence assignments are inferred only from recognizable path segments; ambiguous paths are grouped as **Unassigned** rather than guessed. The analytics are diagnostic workload summaries, not measures of submission compliance.

## Visual analytics and management dashboard

The desktop application includes a dedicated **Visual Analytics** workspace with interactive Qt charts for sequence trends, module distribution, review status and reviewer workload; a sequence-by-module heatmap; reviewer performance metrics; and frequently triggered rules. Charts support drag-to-zoom and double-click reset. The sequence trend can be filtered to an individual sequence.

Management exports are available as:
- **Standalone HTML:** self-contained inline SVG charts, module heatmap, reviewer performance, rule frequency, methodology and a reviewer-name filter. No external web assets are loaded.
- **CSV:** long-form management dataset covering sequence trends, module distribution, heatmap cells, rule frequency, review status and reviewer performance.

Reviewer completion rates are descriptive workload metrics, not staff rankings. Turnaround is calculated only where the sidecar contains both the first recorded review timestamp and a resolved/accepted timestamp. Missing timestamps are reported as unavailable. Analytics and exports cover only selected implemented validation checks and remain separate from submission content.

## Validation intelligence dashboard

The desktop dashboard aggregates the latest validation run and locally retained report snapshots. It provides:

- **Sequence trends:** finding counts by four-digit sequence across saved runs. A trend begins only after multiple snapshots exist.
- **Module distribution:** finding counts by inferred CTD top-level module; uncertain paths remain Unassigned.
- **Review status:** Open, In Review, Resolved, and Accepted counts, based on the latest run and the external reviewer sidecar.
- **Frequently triggered rules:** the ten most common rule IDs in the latest run.
- **Reviewer workload and turnaround:** assignments and completed review counts by reviewer, with average elapsed time from first recorded review entry to resolution/acceptance where timestamps exist.

Each validation run is saved as an immutable JSON snapshot under the per-submission `.open-ectd-validator` history directory beside the submission folder. Snapshots and reviewer decisions remain outside the eCTD package. Older runs created before snapshot history was introduced are not reconstructed automatically; they can be loaded into the dashboard only by running validation again or importing a report in a future enhancement.

### Transparent operational score

The initial score is deliberately simple and configurable through `calculate_quality_score(findings, config)` in `dashboard.py`:

`score = clamp(100 - Σ(severity weight × review-status multiplier), 0, 100)`

Default severity weights: ERROR 5.0, WARNING 2.0, INFO 0.25. Default status multipliers: Open 1.0, In Review 0.75, Resolved 0.25, Accepted 0.5. The dashboard shows the formula and uses these weights only as an operational prioritization signal. Adjusting weights or multipliers changes the score without changing validation findings. The score is **not** a regulatory compliance score, validation pass/fail, authority acceptance prediction, or certification. A score of 100 means only that this configured arithmetic produced no penalty for the findings in the selected checks.

## Multi-submission portfolio intelligence

The portfolio engine in `open_ectd_validator.portfolio` aggregates locally imported validation snapshots and reviewer sidecars across projects. Each project record accepts metadata for project, product, application and regulatory authority, a list of report snapshots, and optional resolution-store data. It compares project-level finding totals, authority/product/application coverage, recurring rule IDs, open-review age, overdue reviews, bottlenecks and quality trends across saved runs.

The desktop workflow accepts multiple JSON validation reports and exports a self-contained HTML portfolio dashboard. Imported reports can be enriched with product, application and authority labels before comparison. A single snapshot per project is a baseline only; meaningful trend analysis requires multiple dated snapshots. Overdue review detection uses recorded reviewer timestamps and a configurable age threshold (default 72 hours); records without usable timestamps are not silently classified as overdue.

The desktop workflow now maintains a persistent local project registry at `~/.open-ectd-validator/portfolio/registry.json` (Windows resolves this beneath the current user's home directory). When importing reports, assign the selected snapshots to an existing project or create a project with a unique ID, product, application and authority. Reports are copied into the registry's adjacent `snapshots` directory, grouped under the project, sorted by report timestamp and deduplicated by SHA-256 of the report bytes. The original report and submission package are not modified. If the source submission's reviewer sidecar is present, its path is associated with the imported snapshot so current review decisions can be incorporated into the portfolio. Keep the registry and its snapshots backed up together. Moving the registry requires preserving relative folder structure or re-importing source reports.

### Submission sequence lifecycle intelligence

The portfolio dashboard now normalizes finding identity across four-digit sequence folder names using the rule ID, sequence-independent relative path and diagnostic message. It shows first/last observed timestamps, the sequences in which a finding appeared, how many snapshots contained it, and whether it recurred across sequences, persisted into the latest snapshot, appeared once, or was not reproduced in the latest snapshot. A per-snapshot sequence timeline also shows finding counts by sequence.

These lifecycle labels are evidence-tracking aids, not automated remediation decisions. “Not reproduced in latest snapshot” does not mean resolved, accepted by an authority, or proven corrected. Different findings can share a rule or path without sharing an underlying root cause. Finding identity depends on the stability of the reported path and message; changed wording or location can produce a separate lifecycle record. The analysis uses imported JSON snapshots only.
### Interactive application lifecycle workspace

The multi-submission portfolio workflow opens inside the Visual Analytics workspace and adds an **Application lifecycle** tab. It includes:

- An application selector that filters the sequence timeline and finding table.
- A lifecycle-state filter for recurring, persistent, not reproduced in latest snapshot, and observed-once findings.
- A sequence timeline chart with series grouped by application and sequence.
- An application comparison chart showing latest-snapshot finding counts alongside recurring finding counts.
- A finding-level table with rule, normalized path, observed sequences, snapshot/occurrence counts, and first/last observed timestamps.
- Double-click drill-down for each lifecycle finding, showing source report snapshot references, per-snapshot severity/path/line/column/source/technical details, recommendations, and the finding's reviewer disposition.
- Reviewer audit history showing actor, UTC timestamp, event type, and previous/new field values for each correlated finding ID.
- An export action for the self-contained portfolio HTML report.

The comparison is descriptive, not a league table: applications can differ in size, scope, selected validation checks, and number of imported snapshots. Interpret counts in that context. The lifecycle matching heuristic and its non-remediation caveat still apply. Drill-down details are read from locally imported report snapshots and reviewer sidecars. The sidecar audit history is operational evidence, not cryptographically tamper-proof.

### Reviewer audit trail

Every change to a finding's status, reviewer, comment or resolution note now appends an audit event to the separate reviewer sidecar. Each event records a unique event ID, finding ID, UTC timestamp, actor, event type and field-level previous/new values. Existing events are retained when later decisions are saved. The audit trail is operational history, not a cryptographically signed or tamper-proof audit log; protect and back up the sidecar using the organization's normal records controls.

Portfolio metrics aggregate only imported report snapshots and reviewer metadata. They do not read, copy or upload original submission documents. Recurring rule counts are diagnostic frequencies, not evidence that one underlying root cause explains multiple findings. Overdue and bottleneck indicators depend on the quality of review timestamps and assignment metadata.

## Finding details and report exports

Each finding is recorded independently with its rule ID, severity, message, affected relative path, and recommended action. XML parser and local XSD/DTD validation diagnostics also retain line and column coordinates where the parser supplies them, plus category, source, and technical diagnostic context. Not every filesystem or structural check has a meaningful line/column coordinate.

After running checks, use **Export HTML report**, **Export CSV findings**, or **Export JSON report** in the desktop application. Reports include the submission folder, UTC generation time, application version, severity totals, unique triggered rules, and detailed findings. HTML is self-contained and designed for browser review and printing. CSV is UTF-8 with a byte-order mark for spreadsheet compatibility. JSON preserves all finding fields for downstream analysis.

An empty report means only that the selected implemented checks returned no findings. It is deliberately labelled **No findings from selected checks**, never “compliant” or “passed regulatory validation.”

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

## EU Module 1 pre-check scope and setup

The EU v3.2.2 option checks for `eu-regional.xml` at the root of each detected four-digit sequence folder. If a local DTD is selected, the application validates that file against the DTD. Select the EU M1 v3.1 DTD from the official EMA package (the EMA states the DTD from v3.1 remains valid for M1 v3.1.1). Keep `eu-envelope.mod`, `eu-leaf.mod`, and any other package dependencies in their original relative locations beside the DTD. The application does not download schemas, and the user is responsible for choosing the applicable official package. A missing DTD selection means only the regional backbone presence check is performed. This pre-check does not validate all EU M1 metadata, controlled vocabularies, file formats, placement rules, or EU Validation Criteria v8.2.

## Checksum scope and limitations

The current checksum check is deliberately narrow: it computes the MD5 digest of the bytes in a sequence's `index.xml` and compares it with the single 32-character hexadecimal token found in `index-md5.txt`. If the file has a different layout, it is not guessed; a warning is emitted for manual review.

MD5 is used here only as a legacy file-integrity comparison where a submission workflow expects it. It is not a secure modern cryptographic hash and must not be used for security or authenticity decisions.

The presence or absence of `index-md5.txt` is not treated as a universal regulatory requirement by this generic tool. Confirm the applicable eCTD version and regional technical specification.

## Sequence and lifecycle scope

The current sequence inspection recognizes four-digit folders directly beneath the selected root. It checks for `index.xml`, reports numbering gaps informationally, and detects duplicate non-empty leaf IDs within each sequence's index. It does not yet validate the full eCTD lifecycle, operation attributes, document replacement relationships, sequence history, or regional sequence rules.

Leaf references are resolved relative to the sequence folder containing the index. Remote URI references are not checked. References that remain inside the selected submission root are permitted, including relative paths to earlier sequences.

## Validation profiles

The YAML profile catalogue keeps specification versions and implementation status explicit:

- `profiles/fda_ectd_3_2_2.yaml`: FDA eCTD v3.2.2 / US Regional DTD 3.3 profile. It includes the independent, opt-in Criterion 2 file-presence pre-check.
- `profiles/fda_ectd_4_0.yaml`: FDA eCTD v4.0 reference catalogue. This is **not an executable v4.0 validator**.
- `profiles/eu_ectd_3_2_2.yaml` and `profiles/eu_ectd_4_0.yaml`: EU regional profiles for ICH v3.2.2 and v4.0.
- `profiles/health_canada_ectd_3_2_2.yaml`: Health Canada v3.2.2 regional profile.
- `profiles/australia_ectd_3_2_2.yaml` and `profiles/australia_ectd_4_0.yaml`: TGA regional profiles for ICH v3.2.2 and v4.0.
- `profiles/japan_ectd_4_0.yaml`: PMDA domestic v4.0 reference profile.

The regional manifests distinguish reference-only coverage from executable checks. The EU v3.2.2 profile now includes a limited independent pre-check for the presence of `eu-regional.xml` and optional validation against a user-selected local EU regional DTD. This is not full EU M1 validation and does not implement the individual EU Validation Criteria v8.2, controlled vocabularies, accepted file formats, or all placement and metadata requirements. Other regional profiles remain reference catalogues.

Rule statuses are explicit:

- `implemented_generic`: a generic application check exists; this is not by itself a claim that an FDA validation criterion has been implemented.
- `implemented_independent_precheck`: an independent local pre-check exists; it is not an authority-certified validation result.
- `planned`: identified for future development.
- `not_implemented`: known scope, not yet automated.
- `reference_only`: retained as supporting reference information.

The v3.2.2 FDA criterion 2 check verifies only the presence of `us-regional.xml`, not its XML validity, DTD conformance, or metadata. FDA's v3.2.2 criteria document states that error codes 2 through 7 are not validated by a commercial off-the-shelf product; this independent implementation must not be presented as an FDA-certified result.

### eCTD v4.0 message intelligence and Appendix 2 rule engine

The isolated \`open_ectd_validator.v4\` package now includes:

- A parser for the HL7 RPS message hierarchy, mapping message, application, submission unit, sequence number, Context of Use, Document Reference, document metadata and selected identifiers into v4 domain models.
- Local-only ICH schema package inspection and validation using an explicitly selected XSD entry point.
- Versioned Genericode imports and exact-release vocabulary-to-field mappings.
- Context of Use relationship checks and v4-specific lifecycle reconstruction, including suspension, replacement relationships and document reuse. Document entities are not assigned v3.2.2 New/Replace/Append/Delete operations.
- A declarative ICH Appendix 2 rule catalogue and execution engine. The desktop **Analyze eCTD v4.0 messages and Context of Use** workspace now runs schema validation and the implemented harmonized checks and displays findings, executed rules and skipped rules.

**Important release-provenance boundary:** the ICH website lists Implementation Guide v1.7, endorsed June 2026, and CV package v1.0.3 / Code List v7.0. The current v1.7 ZIP could not be retrieved for a direct Appendix 2 text comparison during this implementation. Therefore, the initial executable rule catalogue records its source text as the publicly accessible ICH Implementation Guide v1.5 Appendix 2 and marks v1.7 verification as pending. The engine reports both the source rule-pack version and the operator-selected target version; it does not silently label v1.5 text as verified v1.7 rules.

The initial executable catalogue covers selected message-level checks for submission-unit identity and status, sequence number, Context of Use identifiers/status/priority, related-context identifier presence, Document Reference presence, keyword code-system syntax, Submission and Application identifiers/codes, and Document identifiers/title/checksum/path. When a package root is supplied, it also checks the exact `submissionunit.xml` name, the adjacent `sha256.txt`, the message checksum, sequence-folder placement, document file existence and SHA-256 integrity, and selected file/folder/path length and character constraints. Some rules remain deliberately skipped because they require an exact regional vocabulary, application history, forward-compatibility mapping, or further source verification. The unassociated-file check (eCTD4-069) remains unimplemented because complete regional package inventory rules are needed to avoid false positives. Rule failures are reported as errors because Appendix 2 states that a submission unit failing one or more message validation criteria is returned for correction and resubmission.

The engine can optionally validate the message against the selected local ICH XSD before executing business checks. Schema validation is reported separately from business-rule execution. The current implementation is a partial independent validator, not complete ICH v4.0 validation and not a regulator-certified tool.

**Not yet implemented in this rule-engine milestone:** complete Appendix 2 v1.7 rule coverage; all application-history and forward-compatibility rules; full Context of Use code/keyword vocabulary applicability; regional Module 1 rules; all package-level checks (including \`sha256.txt\` parsing and verification, complete package inventory, path/name limits and unassociated-file detection); and all document checksum algorithms. Those must be implemented only after their exact source rules, conditions and applicable package versions are verified.

The repository does not bundle ICH schemas or Genericode packages. Operators must download the official package and preserve the \`coreschemas\` and \`schema\` directory structure. The schema inventory fingerprint records the selected files but does not authenticate their official provenance.

Current reference baseline recorded in \`profiles/ectd_v4_0_package_manifest.yaml\`:

| Specification | Version |
| --- | --- |
| ICH eCTD v4.0 Implementation Guide | 1.7 |
| ICH Controlled Vocabulary package | 1.0.3 |
| ICH Code List | 7.0 |
| FDA Regional eCTD v4.0 Module 1 IG | 1.9 |
| FDA Regional Controlled Vocabulary package | 1.2 |
| EMA Regional eCTD v4.0 IG | Draft 1.3 |
| EMA Regional Controlled Vocabulary | 4 |

Regional requirements remain separate from the harmonized ICH message rules. The current ICH guide itself states that the harmonized implementation guide must be used with the relevant Regional/Module 1 guidance.

### Regional profile baselines checked on 2026-12-10

| Jurisdiction | eCTD track | Regional baseline recorded | Status in this repository |
| --- | --- | --- | --- |
| European Union | v3.2.2 | EU M1 3.1.1; validation criteria 8.2; harmonised guidance 6.0.1 | Reference catalogue only |
| European Union | v4.0 | EU IG draft 1.3; CV 4; validation criteria 1.1 final | Reference catalogue only; transition underway |
| Health Canada | v3.2.2 | Validation rules 5.3, effective 2025-05-31; Canadian M1/REP references | Reference catalogue only |
| Australia (TGA) | v3.2.2 | AU Module 1 and Regional Information 3.2; validation criteria 3.2 | Reference catalogue only |
| Australia (TGA) | v4.0 | AU Module 1 v4.0 package published April 2025; pilot/adoption status must be reconfirmed | Reference catalogue only |
| Japan (PMDA) | v4.0 | Domestic implementation package updated 2026-11-12; package sub-version pending extraction | Reference catalogue only |

**Important transition notes:** EU eCTD v4.0 is optional for new CAP MAAs and is moving toward strongly recommended use from Q1 2027 and mandatory use from Q1 2028; v3.2.2 remains accepted during transition. Health Canada's published v3.2.2 validation rules are version 5.3. ICH's regional implementation roadmap lists Canada's v4.0 voluntary implementation in 2028 and mandatory implementation in 2030, so a Canadian v4.0 executable profile should wait for the regulator's own implementation package. TGA's v4.0 package and Japan's domestic package are recorded as separate v4.0 tracks, not inferred from v3.2.2 rules.

The profile catalogue intentionally does not yet include GCC or Thailand rules. We need their current authority-specific technical packages and validation criteria before creating defensible rule manifests; a generic regional placeholder would risk suggesting nonexistent coverage.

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

- Full eCTD v3.2.2 structural and lifecycle validation.
- Executable eCTD v4.0 message, schema, controlled-vocabulary, and lifecycle validation.
- FDA v4.0 Regional Module 1 rules and criterion-by-criterion validation checks.
- FDA criterion 2 pre-check is limited to file presence. EU M1 support is limited to `eu-regional.xml` presence and optional user-supplied local DTD validation. Individual FDA, EU, Health Canada and other regional criteria remain unimplemented unless explicitly listed above.
- Broader checksum coverage and authoritative format-specific checksum parsing.
- PDF readability and metadata checks.
- PDF report export (HTML reports can be printed to PDF from a browser).
- Windows installer and offline installation tests.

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


## Profile-driven regulatory rule engine

The validation pipeline now supports selecting a versioned YAML authority profile. The rule engine executes only Python handlers explicitly registered by the application and returns a rule-coverage ledger alongside validation findings.

- **Profile isolation:** each profile is evaluated independently; FDA checks are not inherited by EU, Health Canada, Australia, or Japan profiles.
- **Explicit execution states:** executed, skipped because not implemented, skipped because no handler is registered, skipped because required local configuration is missing, and failed.
- **No silent passes:** planned, reference-only, and not-implemented rules are never executed or treated as passed.
- **Provenance:** findings emitted by profile handlers retain the first linked profile source (title, version, and URL) unless the validator provides a more specific source.
- **Failure handling:** a handler failure creates an `ENGINE-001` warning and a failed execution record rather than crashing the full validation run.
- **Local configuration:** EU DTD checks require the user to select the relevant local DTD package. No official schemas are downloaded automatically or redistributed.
- **Generic coverage:** profile entries explicitly marked `implemented_generic` are recorded as covered only when their rule IDs are connected to the generic pipeline.

The desktop application includes a regulatory profile selector. Choosing a profile runs its supported checks and records the execution ledger in JSON report snapshots and HTML exports. The FDA v3.2.2 profile currently executes criterion 2 and criterion 4 presence pre-checks, XPath-based leaf and lifecycle pre-checks for criteria 1034, 1051, 1068, 1085, 1102, 1136, 1170 and 1289, plus a scoped criterion 1306 pre-check for unreferenced files beneath immediate M1-M5 directories, and selected generic structural checks. Criterion 1306 is not a complete FDA file-inventory implementation: sequence-level and UTIL resources and exceptional file classes are outside its scope. The EU v3.2.2 profile executes the regional backbone presence check and, when a local DTD is selected, its DTD load/conformance pre-checks. Other profile criteria remain visibly unimplemented until an independently tested handler is added.

When an eCTD v4.0 profile is selected, the v3.2.2-specific sequence, index.xml, MD5, FDA criterion 2, and EU M1 pre-checks are not inherited. Only generic XML well-formedness and explicitly registered v4.0 handlers may run. No v4.0 regulatory handlers are currently claimed as implemented.

This is the first rule-engine foundation, not full authority validation. Rule-by-rule regulatory implementation still requires exact current source criteria, version-specific fixtures, boundary tests, and independent review. A profile being selectable does not mean its listed criteria are all supported.


## Regulatory vocabulary and finding semantics

The validator now attaches a structured vocabulary record to each finding. This is separate from rule execution: vocabulary metadata explains the meaning and context of a diagnostic; it does not cause a rule to execute or imply that a regulatory criterion has passed.

### Vocabulary dimensions

- **Regulatory domain:** backbone and sequence structure, file reference integrity, file inventory and placement, XML well-formedness, schema conformance, regional metadata, controlled vocabulary, document format, document metadata, lifecycle operations, checksum integrity, transmission, and Study Tagging Files.
- **Object type:** sequence folder, backbone XML, leaf reference, content file, regional backbone, DTD/XSD package, controlled value, PDF document, lifecycle operation, checksum file, or transmission package.
- **Failure mode:** missing required object, unreferenced object, dangling reference, invalid XML, schema violation, invalid value, invalid location, invalid format, invalid lifecycle, or integrity mismatch.
- **Evidence type:** the kind of local inspection that supports the finding.
- **Remediation class:** add/restore, add reference, remove/relocate, correct XML, correct schema package, correct value, replace document, review lifecycle, regenerate checksum, or manual regulatory review.
- **Authority context:** authority, eCTD version, criterion ID/title, validation group, authority severity, effective date, source version and source URL.
- **Implementation scope:** explicit description of what the current check does and does not inspect.

### FDA v3.2.2 vocabulary records

The first authority-specific mappings include criteria 2 through 7, 1034, 1051, 1068, 1085, 1102, 1136, 1170, 1289 and 1306 from FDA *Specifications for eCTD Validation Criteria* version 4.7, effective 2026-10-16.

| Criterion | FDA group | FDA severity | Vocabulary domain | Current implementation |
|---|---|---|---|---|
| 2: Missing us-regional.xml | File checks | High | Regional metadata | Independent sequence-root file-presence pre-check |
| 4: Submission containing no files | File Check | High | Submission inventory | Recursive empty-package pre-check |
| 1034: Invalid leaf operation | File checks | Medium | Leaf operation metadata | XPath detects missing operation attribute |
| 1051: Extraneous leaf path | File checks | Medium | Leaf operation metadata | XPath detects Delete plus href |
| 1068: Extraneous modified-file path | File checks | Medium | Leaf operation metadata | XPath detects New plus modified-file |
| 1085: Leaf path exceeds 230 characters | File checks | Medium | Leaf href metadata | XPath checks href string length |
| 1102: Invalid characters in leaf path | File checks | Medium | Leaf href metadata | XPath checks restricted characters |
| 1136: Omitted leaf path | File checks | Medium | Leaf href metadata | XPath detects missing href |
| 1170: Omitted modified-file path | File checks | Medium | Lifecycle metadata | XPath detects Append/Replace/Delete without modified-file |
| 1289: Omitted leaf title | File checks | Medium | Leaf metadata | XPath detects missing title |
| 1306: No leaf element for file | File checks | High | File inventory and placement | Scoped M1-M5 unreferenced-file pre-check |

FDA's High severity is distinct from the application's generic ERROR/WARNING/INFO severity. Both are retained in the finding record; the report must not conflate them. Criterion 1306's implementation scope is deliberately limited to files under immediate M1-M5 directories and does not claim complete FDA inventory semantics.

Generic rule families receive taxonomy labels but do not receive fabricated FDA criterion IDs or authority metadata. Unknown rule IDs remain explicitly unclassified. The vocabulary is versioned independently and is not a substitute for the current authority profile, technical specifications, or a full validation engine.

### Report output

JSON retains a nested `regulatory_context` object and a `regulatory_summary`. HTML displays the authority/criterion context and summaries by regulatory domain, failure mode and remediation class. CSV flattens the same context into filterable columns, including authority, criterion, severity, domain, evidence, remediation and implementation scope.

**Primary source:** [FDA eCTD Submission Standards for v3.2.2 and Regional M1](https://www.fda.gov/drugs/electronic-regulatory-submission-and-review/ectd-submission-standards-ectd-v322-and-regional-m1) and [FDA Specifications for eCTD Validation Criteria](https://www.fda.gov/media/87056/download?attachment=).


## Regulatory Rule Knowledge Base

A curated, versioned knowledge base is packaged at `open_ectd_validator/data/regulatory_knowledge_base.yaml`. It is explanatory and traceability metadata, separate from executable rule handlers.

The first release contains:

- **FDA criterion catalogue:** sourced records for criteria 2 through 7, 1034, 1051, 1068, 1085, 1102, 1136, 1170, 1289 and 1306, including criterion ID, title, validation group, regulatory severity, effective date, source version, implementation status and the exact limits of the current independent pre-checks. This is explicitly a partial catalogue, not the full FDA criteria set.
- **ICH terminology:** eCTD, CTD, sequence, leaf element, modified-file, dossier, submission, application, regional Module 1, XML backbone, STF, controlled vocabulary, DTD, XSD and Context of Use.
- **CTD hierarchy:** Modules 1–5 and core section headings, with Module 1 explicitly marked regional and Modules 2–5 marked harmonised.
- **Version-specific lifecycle vocabulary:** New, Append, Replace and Delete semantics for eCTD v3.2.2, including whether a target, modified-file reference and content file are expected. The v4.0 record is deliberately separate and does not reuse v3.2.2 operation semantics.
- **Authority terminology:** contextual entries for FDA, EMA, Health Canada, TGA and PMDA. These entries are not presented as executable validation criteria.
- **Traceability relationships:** supported rule IDs connect to criterion records, terminology, CTD modules, local evidence descriptions, remediation guidance and governing sources.

### Python knowledge-base API

```python
from open_ectd_validator.knowledge_base import (
    get_criterion,
    get_lifecycle_operation,
    get_module,
    get_rule_relationship,
    get_term,
    search_terms,
)

criterion = get_criterion("1306", authority="FDA")
operation = get_lifecycle_operation("replace", version="3.2.2")
module = get_module("M5")
term = get_term("LEAF")
matches = search_terms("Regulatory Enrolment Process")
relationship = get_rule_relationship("FDA-CRIT-1306")
```

The loader validates catalogue structure, unique identifiers and source/relationship references. The query API returns copies so callers cannot mutate the loaded catalogue accidentally. The YAML catalogue is included in package builds.

**Lifecycle caution:** v3.2.2 operation semantics are based on the ICH specification's leaf operation and `modified-file` model. eCTD v4.0 uses a different message/document/Context of Use model; this catalogue does not assert a one-to-one operation mapping. Authority-specific implementation guides may add constraints and must take precedence for regional execution.

**Primary references:** [ICH M4(R4) CTD organisation](https://ich.org/guidelines/m4/), [ICH eCTD v3.2.2 specification](https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v3-2-2-specification-and-related-files/), [FDA eCTD v3.2.2 standards](https://www.fda.gov/drugs/electronic-regulatory-submission-and-review/ectd-submission-standards-ectd-v322-and-regional-m1), [EMA eCTD resources](https://esubmission.ema.europa.eu/ectd/index.html), [Health Canada validation rules](https://www.canada.ca/en/health-canada/services/drugs-health-products/drug-products/applications-submissions/guidance-documents/ectd/notice-validation-rules-regulatory-transactions-submitted-health-canada-electronic-common-technical-document-format-2016-12-1.html), [TGA AU Module 1 v3.2](https://www.tga.gov.au/resources/resources/user-guide/ectd-au-module-1-and-regional-information-v32), and [PMDA eCTD implementation](https://www.pmda.go.jp/int-activities/int-harmony/ich/0009.html).


## Regulatory Knowledge Explorer

The desktop application includes an offline **Regulatory Knowledge Explorer**, opened from the main window. It presents six searchable reference views:

1. **FDA criteria:** criterion identifier, title, severity, effective date and implementation status.
2. **Terminology:** preferred terms, aliases, scope and applicable versions.
3. **CTD hierarchy:** Modules 1–5, harmonised/regional classification and available section headings.
4. **Lifecycle:** version-specific operation semantics, target expectations and content-file expectations.
5. **Authorities:** contextual terminology for FDA, EMA, Health Canada, TGA and PMDA.
6. **Rule traceability:** links from supported rule IDs to criteria, modules, terminology and evidence descriptions.

Select any row to inspect its complete catalogue record. **Open selected source** launches the first linked specification or authority resource in the system browser. Search filters all six views at once. The catalogue is loaded locally from the packaged YAML file; the explorer does not require a network connection to browse it. Opening a source URL requires an internet connection.

The explorer is a reference and navigation aid, not a regulatory decision engine. Its FDA criteria catalogue currently contains only the explicitly curated criterion records described above. Authority terminology is contextual and must not be interpreted as a complete regional glossary or as executable validation requirements.


### Finding-to-knowledge drill-down

After a validation run, select an entry in **Finding knowledge drill-down** and choose **Explain selected finding**. The explorer opens a finding-specific context view containing:

- The original finding identity, severity, message, path and recommendation.
- Curated authority, standard, criterion ID/title and regulatory severity when an explicit mapping exists.
- Related CTD modules and terminology from the rule relationship catalogue.
- Evidence description, remediation guidance and source specification metadata.
- A source selector that opens the linked authority specification in the system browser.

Mappings are intentionally conservative. For example, FDA criterion 1306 resolves to its criterion record, M1–M5 scope, leaf/document terminology and FDA source. A generic `REF-001` finding receives generic classification only; the application does not invent an FDA, EMA or other authority criterion for it. If a rule has no curated relationship, the context view says so.

This is a traceability and explanation feature, not an automated interpretation of the full submission or a regulatory decision. The source specification remains authoritative, and the user must confirm that its version applies to the submission date and regulatory pathway.


### Regulatory remediation intelligence

Reviewer decisions can now be supplemented with a structured corrective-action plan for each finding. Open **Manage reviewer decisions**, select a finding and choose **Manage corrective-action plan**. Plans are stored in the same external reviewer sidecar, never in the eCTD submission package.

A plan records:
- Action owner, plan status, corrective action and rationale.
- Curated authority/criterion context and suggested remediation text when a rule relationship exists.
- Evidence description, evidence type and a controlled document or repository reference. Evidence files themselves are not copied or uploaded by this feature.
- Verification steps with Pending, Pass or Fail outcomes, verifier identity and result notes.
- An independent approval record with reviewer, timestamp and rationale.

Approval is gated: at least one evidence record and a passing result for every verification step are required. A plan with no verification steps cannot be approved. Plan creation, edits, evidence additions, verification and approval append events to the existing reviewer audit trail. The validator finding remains unchanged and validation results are not overwritten by reviewer decisions.

The plan status **Verified** means the configured internal verification workflow was completed. It does not mean that an authority accepted the correction, that the submission is compliant, or that the original finding was necessarily cleared in a new validation run. Re-run the relevant checks and compare report snapshots to assess whether the finding is reproduced. Evidence references should point to controlled records in the organization's approved document repository; this release does not yet manage evidence-file attachments, electronic signatures, or tamper-proof audit storage.


### Remediation effectiveness dashboard

The portfolio workspace includes a **Remediation effectiveness** tab. It compares each imported corrective-action plan with validation report snapshots generated before and after the plan creation timestamp. The view reports plan status, owner, evidence-record count, verification pass/total, internal approval and the latest post-action validation outcome. It can be filtered by application and is available alongside application lifecycle analytics.

Outcome categories are deliberately evidence-based:
- **Reproduced after action:** the finding ID remains in the latest imported post-action report.
- **Not reproduced after action:** the finding appeared in a pre-action report and is absent from the latest imported post-action report.
- **Awaiting post-action snapshot:** no later imported report is available.
- **No baseline finding:** the finding was not observed in the available pre-action snapshots.

These categories describe snapshot observations only. They do not prove that a corrective action caused the finding to disappear, establish that all related issues are resolved, or indicate regulatory acceptance. Comparisons use stable finding IDs and require snapshots and reviewer sidecars to be imported into the local portfolio registry. The dashboard also appears in the standalone portfolio HTML export.


## Regulatory change impact intelligence

The desktop application includes a **Regulatory Change Impact Intelligence** workspace backed by `open_ectd_validator.change_impact`. It provides a local change register for manually recording publications and revisions from official authority sources. Each record can capture authority, source ID, publication and effective dates, previous/new versions, reviewer-entered affected versions, source URL, change summary and review status.

The impact engine matches the selected source ID against explicit source references in the curated knowledge base and YAML validation profiles. It surfaces candidate impacts across:
- Profile rules and their implementation status.
- Curated regulatory criteria.
- Controlled terminology and CTD modules.
- Version-specific lifecycle operations.
- Affected profile identifiers.

Change records and impact assessments are stored locally at `~/.open-ectd-validator/regulatory-changes/changes.json`, outside submission packages. Reviewers can move records through New, Under Review, Impact Assessed, Action Required, Implemented, Closed and Not Applicable. Status changes require a reviewer and note and preserve the previous/new status in a review history.

**Important scope boundary:** this is a manually curated source watchlist, not an automatic regulator-site crawler, RSS monitor or legal interpretation service. It does not fetch publications, compare document contents, infer a legal severity, determine whether a change applies to a specific application, or decide implementation deadlines. A source match means only that the local knowledge base or profile explicitly references that source. Reviewers must inspect the current official publication, transition dates, applicability and affected submissions before assigning actions. An incomplete or outdated local catalogue can miss impacts.


When the local portfolio registry is available, an assessment also shortlists projects by authority and scans imported report snapshots for findings whose rule IDs are linked to the changed source. It reports candidate applications, historical snapshot dates and matching rule IDs. This is a prioritisation aid: authority matching is metadata-based, and version applicability remains unverified unless the project registry contains explicit version metadata. A snapshot without a matching rule cannot be treated as unaffected.


## Regulatory specification version comparator

The desktop application includes a **Regulatory Specification Version Comparator** for two locally selected specification documents. It records SHA-256 fingerprints and compares normalized extracted text, reporting added, removed and modified text hunks, conservatively detected section headings, candidate criterion/rule identifiers, and candidate date strings. The comparator can export HTML, JSON and CSV difference reports.

Supported formats:
- Built-in text extraction: TXT, Markdown, CSV, TSV, HTML, XML, JSON, YAML.
- Optional document extraction: PDF, DOCX and XLSX. Install with `pip install -e ".[documents]"`.

PDF text extraction does not perform OCR. Scanned pages, images, annotations and complex table layouts may not be represented completely. Office/PDF extraction order may differ from visual reading order. The comparator retains source paths and SHA-256 fingerprints in its report, but does not modify source documents.

Candidate criterion IDs and dates are text-pattern matches only. Section detection is heuristic. A changed passage is not automatically treated as a changed regulatory requirement, and a date string is not automatically accepted as an effective date. The tool does not infer severity, legal applicability, transition obligations or required implementation actions. Reviewers must compare the official documents, confirm the change, then record the verified regulatory impact in the Regulatory Change Impact workspace. The comparator is a document-difference aid, not a regulatory interpretation or compliance determination.


The XML text extractor rejects DTD and entity declarations rather than resolving them. CSV exports neutralize spreadsheet-formula prefixes in untrusted extracted text. The comparator uses line-based matching and should be reviewed visually against the original source, especially for long documents with repeated boilerplate.


Where a text-extracted identifier exactly matches a curated knowledge-base criterion or rule relationship, the comparison report records that explicit match and its authority/source references. The match is surfaced as traceability evidence only. The **Record confirmed change** action carries the comparison ID, document fingerprints, summary and exact knowledge-base matches into the local Regulatory Change Register, where a reviewer selects the governing source and assesses potential portfolio impact.


### Regulatory semantic change classification

The specification comparator now includes an explainable semantic classification layer. It examines each text-difference hunk and reports candidate categories for:
- Effective/implementation-date wording.
- Controlled vocabulary, terminology and code-list changes.
- eCTD lifecycle and Context of Use changes.
- Modified validation-criterion wording.
- Newly added normative requirement wording (for example, must, shall or required).
- Removed normative text, distinguishing explicit withdrawal wording from a passage that was simply removed.
- Guidance, clarification and illustrative-text changes.
- Text changes that do not match a configured category.

Each classification includes its text-change type, matched evidence, candidate rule identifiers, method description and a mandatory human-review flag. Categories are deterministic pattern matches with ordered rules. They are not semantic AI, legal interpretation or a finding that a requirement has actually been introduced, changed or withdrawn. In particular, a removed normative passage without explicit withdrawal wording is labelled **removed requirement text**, not a confirmed withdrawal.

The JSON and HTML reports include the classification output; CSV differences include candidate semantic categories. The desktop comparator displays the classifications and carries them into the Regulatory Change Register comparison reference. The register still requires a reviewer to confirm the official source, authority, publication/effective dates, applicability and actions.

The classifier is intentionally conservative and can miss paraphrases, meaning conveyed by tables or diagrams, cross-section context and scanned text. It does not assign regulatory severity, determine applicability to an application, infer implementation deadlines or automatically change validation profiles.


## Regulatory change-to-rule mapping and implementation planning

When a reviewer records a specification comparison in the local Regulatory Change Register, the application now generates a **draft implementation plan** from the comparison's candidate semantic categories and the source-linked impact assessment.

The planner creates traceable review tasks for candidate effective-date, controlled-vocabulary, lifecycle, validation-criterion, new-requirement, withdrawal, removed-normative-text and guidance changes. Candidate rule identifiers are retained. A candidate rule is linked to a profile only when the existing impact assessment contains an explicit matching rule/profile record; unmatched identifiers remain visibly unlinked and are not assigned an inferred source or profile.

The **Manage proposed rule implementation plan** workspace supports:
- Assigning an owner and target date to each task.
- Recording task progress and reviewer notes.
- Recording external regression-suite outcomes with a run/evidence reference and recorder.
- Requiring the latest regression check to pass before independent task approval.
- Requiring every proposed task to be approved before the overall plan can be approved.
- Preserving task history, previous/new status values, reviewer and regression references in the local change register.

**Activation is deliberately not implemented.** This workflow does not edit YAML profiles, alter the executable rule registry, change rule severity, or deploy code. Regression results are manually recorded evidence references; the application does not run a test suite from this workspace. A passing recorded test is not proof of regulatory correctness. Rule changes must still be developed, independently reviewed, tested in the normal software workflow and released through a controlled code change. An empty task plan can occur when no configured semantic category was detected; this is not evidence that the specification has no impact.

## Regulatory Rule Change Development Studio

The desktop **Regulatory Rule Change Development Studio** provides a controlled workspace for authoring proposed rule metadata without editing the active `profiles/*.yaml` files. Drafts are stored locally at `~/.open-ectd-validator/rule-studio/studio.json` (beneath the current user's home directory on Windows).

Capabilities:

- Create a proposed rule against an existing authority/profile/version, including rule ID, description, proposed coverage status, severity, criterion flag, source references and rationale.
- Validate the draft with safe YAML parsing and profile-aware checks. Source IDs must resolve to the selected profile or to a complete, explicitly supplied proposed source record. No YAML tags are constructed and no draft content is executed as code.
- Maintain version numbers and a field-change history. Approved and rejected drafts are locked; a new revision must be forked.
- Compare proposed rule metadata with the current profile entry, showing new-rule versus update intent and field-level differences.
- Generate a structured regression specification with positive, negative and scope-boundary fixture templates. The linked Regression Laboratory executes only the allow-listed declarative predicate language against local fixtures; arbitrary Python tests and user-supplied code are never executed.
- Require a passing regression record for the exact current draft version before review, and require an independent reviewer (not the author) to approve or reject it with a note.
- Export an approved YAML profile patch with the rule metadata, source additions, regression specification and approval record.

**Release boundary:** approval does not deploy, activate, or modify a validation profile. Exported patches are review artifacts for a separate controlled release process. Severity, applicability and regulatory interpretation remain subject to source verification and human review. A manually recorded passing run is evidence entered by a user, not an independently verified execution by this application.


## Automated Rule Regression Laboratory

The Rule Change Development Studio now includes an **Automated Rule Regression Laboratory** for executable, local regression testing of proposed rules. Open a saved rule draft, define its declarative predicate, then choose **Open regression laboratory**.

### Executable rule model

The first laboratory release deliberately supports a small allow-listed predicate language rather than executing Python, shell commands, plug-ins or expressions from YAML:

- `path_exists`: trigger when a relative file or directory exists.
- `path_missing`: trigger when a relative file or directory is absent.
- `file_count_gt`: trigger when the number of files at a relative path exceeds a configured non-negative integer.
- `file_count_eq`: trigger when the number of files at a relative path equals a configured non-negative integer.

A rule definition includes a rule ID, severity, finding message, optional recommendation and one predicate. Paths must be relative and cannot traverse outside the selected submission fixture. XML XPath, arbitrary expressions, network calls and user-supplied code are not supported in this first release. These predicates are a controlled execution substrate, not a complete regulatory rule language.

Example:

```json
{
  "rule_id": "FDA-CRIT-0002",
  "severity": "ERROR",
  "message": "Missing US regional backbone",
  "recommendation": "Include the applicable us-regional.xml backbone.",
  "predicate": {
    "operator": "path_missing",
    "path": "us-regional.xml"
  }
}
```

### Fixture generation and execution

The laboratory converts the saved regression specification into a fixture manifest. Each case must be assigned a local fixture directory and expected result (Pass, Fail or Not applicable). Historical finding IDs can be entered for the baseline comparison. The fixture tree is read locally and is not copied into the laboratory store.

For every fixture, the report records:
- SHA-256 fingerprint of the fixture files and relative paths.
- Expected outcome and imported historical baseline observation.
- Proposed-rule outcome and whether it changed from the baseline.
- True positives, false positives, true negatives, false negatives and not-applicable cases.
- Unexpected outcome count and a release-candidate indicator.

When an old executable predicate is available, it can be compared directly. Otherwise, the baseline is explicitly labelled **historical observations** and uses the finding IDs supplied in the fixture manifest. This is not a full historical replay of the entire validator. The report includes fixture-level evidence and can be exported as self-contained HTML.

### Release controls and profile update

The release path has separate gates:

1. The exact rule draft version receives independent approval in the Rule Change Development Studio.
2. The exact saved executable definition is run against the fixture manifest.
3. The latest regression report must contain zero false positives, zero false negatives and zero other unexpected outcomes.
4. A separate release reviewer records approval and rationale in the local laboratory.
5. Only then can the user explicitly apply the approved executable definition to an existing matching rule in the selected YAML profile.

The profile update validates the resulting profile before replacement, creates a timestamped backup beside the profile and records the applied path in the local release record. Reapplying the same release is blocked. New-rule insertion and updates are supported only when the approved Rule Studio draft carries the complete required profile metadata and the rule ID matches the regression specification. The resulting YAML is validated before replacement; a new rule is appended only through this explicit, reviewer-gated release action.

The laboratory history is stored locally at `~/.open-ectd-validator/regression-lab/laboratory.json`, outside submission packages. Historical submission fixtures remain at their original local locations.

**Evidence limitations:** expected outcomes and historical finding IDs are supplied by the user and are not independently verified ground truth. A clean run proves only that the configured predicate matched the labelled fixtures. It does not prove regulatory applicability, complete submission correctness, authority acceptance or absence of defects in untested scenarios. Reviewers should use representative, version-matched, access-controlled fixtures and retain the original validation reports. The laboratory is not a substitute for the full software test suite or a validated release process.


## Advanced XML, PDF and eCTD lifecycle regression checks

The declarative regression language now supports local XML XPath checks, PDF text/structure checks and a first-pass eCTD v3.2.2 lifecycle metadata interpreter.

### XML XPath

Supported predicates:

- `xml_xpath_exists`: XPath result/expression evaluates as true.
- `xml_xpath_count_eq`: selected node-set count equals a configured integer.
- `xml_xpath_text_equals`: first XPath result, converted to text, equals a configured string.

Example:

```yaml
executable_rule:
  rule_id: EXAMPLE-XML-001
  severity: ERROR
  message: Expected document node is missing
  predicate:
    operator: xml_xpath_exists
    path: 0001/index.xml
    expression: boolean(//*[local-name()='leaf'][@ID='doc-001'])
```

The engine uses libxml2 XPath 1.0, supports explicit namespace mappings, disables network access, DTD loading, entity resolution, XPath extension functions and external-document functions, and confines file paths to the selected fixture root. It is not an XSD/DTD validator and does not claim XPath 2.0/3.1 support. A rule author remains responsible for writing an expression that matches the correct versioned authority schema.

### PDF inspection

The optional `documents` extra installs pypdf. The inspector reports:
- Page count, page dimensions and rotation.
- Document metadata and encryption flag.
- Per-page extractable character counts.
- Annotation counts.
- Extractable text and SHA-256 file fingerprint.

Regression predicates include `pdf_text_contains` and `pdf_page_count_gt`. PDF text checks inspect the embedded text layer only. They do not OCR scanned pages, validate PDF/A, inspect every embedded object, establish signature validity, or guarantee visual fidelity. Encrypted or malformed files may require separate handling. The CI workflow installs the documents extra to exercise PDF tests.

### eCTD lifecycle metadata interpretation

The first lifecycle adapter reads leaf operation metadata for the explicitly supported adapter version `3.2.2` and reports New, Replace, Append, Delete or unspecified/unsupported operations. It surfaces the leaf href, modified-file target, operation counts and review notes. A declarative `lifecycle_operation_count_eq` predicate can be used in regression fixtures.

This is a metadata interpretation aid, not a complete lifecycle validator. It does not yet reconstruct a complete sequence history, prove all prior-document target relationships, validate every operation against every authority's criteria, or translate v3.2.2 lifecycle operations into eCTD v4.0 Context of Use semantics. Missing operation metadata is not silently assumed to mean New.

### FDA, EMA and ICH execution coverage

These engines make more rule types executable, but do not make the current FDA, EMA or ICH catalogues complete. Existing profiles retain per-rule implementation statuses and source references. Only rules marked with an implemented status and backed by a registered handler or validated declarative definition execute. Planned, reference-only and not-implemented rules remain visible as skipped coverage, never silently counted as passes.

A production authority rule pack still needs a criterion-by-criterion evidence process:
1. Identify the governing authority, specification, version, effective date and applicability scope.
2. Encode the rule and its exceptions with explicit source traceability.
3. Build positive, negative, boundary and regression fixtures from approved test material.
4. Independently review expected results against the primary specification.
5. Run regression tests and record execution coverage.
6. Release only the approved versioned profile patch.

The current FDA catalogue remains partial (including the explicitly documented criteria 2 through 7, 1034, 1051, 1068, 1085, 1102, 1136, 1170, 1289 and 1306). EU checks remain limited to the implemented regional backbone/DTD and selected pre-checks; the provisional accepted-format matrix must be verified against the official annex before being treated as definitive. ICH terminology and v4.0 infrastructure are not a complete executable ICH validation pack. No FDA/EMA/ICH certification or authority acceptance is claimed.


## ICH sequence history intelligence

The **ICH Sequence History Intelligence Engine** reconstructs document lifecycle state across ordered four-digit eCTD sequence folders using each sequence's `index.xml`. The first adapter is limited to **eCTD v3.2.2**:

- Applies New, Replace, Append and Delete operations to an in-memory active-document register.
- Preserves a logical document identifier and event history across append and replacement chains.
- Resolves the normative v3.2.2 `modified-file="../<prior-sequence>/index.xml#<leaf-id>"` reference by opening the earlier index and matching the exact leaf ID. A conservative path-based fallback remains for legacy fixtures; ambiguous and unresolved targets are reported rather than guessed.
- Tracks active documents by sequence-scoped package path, so identical relative hrefs in different sequences are not incorrectly treated as the same physical file.
- Flags missing or unreadable indexes, unsafe references, unsupported operations, missing document files and duplicate active paths.
- Exports a deterministic JSON lifecycle report with sequence summaries, operation counts, event-level evidence, active documents and limitations.

The engine reads the selected submission and writes reports only to the caller-selected destination. It does not modify eCTD content. Missing operation attributes are treated as New for this v3.2.2 adapter. The implementation does not claim complete ICH conformance, authority-specific exception handling, or v4.0 support. eCTD v4.0 requires a separate Context of Use model and is intentionally rejected by this adapter.


### Document history visual analytics

The local **Visual Analytics** workspace can now load the selected submission's reconstructed eCTD v3.2.2 sequence history. Its Document history tab provides:

- A selectable logical-document event timeline.
- Replacement-chain counts and ordered source-to-replacement path transitions.
- Before/after active-reference comparisons for each processed lifecycle event, including added and removed paths.

This view uses the sequence-history engine's processed events and does not compare the binary contents of PDF or other documents. It does not infer regulatory acceptance or prove that a replacement is substantively equivalent. The feature is limited to the current v3.2.2 adapter.

## Document Content Intelligence Engine

The desktop application includes a **Document Content Intelligence** workflow for comparing an original PDF with a replacement PDF selected from the local filesystem. It can optionally associate the comparison with a processed eCTD v3.2.2 Replace event from the selected submission's sequence history.

The engine records:
- SHA-256 fingerprints, local source paths, page counts and available PDF metadata for both documents.
- Text-layer additions, removals and modified line blocks, with original/replacement line references.
- Candidate heading changes using numbered-heading and uppercase-line heuristics.
- Candidate table-line changes using delimiter and multi-column spacing heuristics.
- Literal PDF metadata field changes and a concise document-level comparison summary.
- Lifecycle context including logical document ID, sequence, operation, leaf ID and href references when a Replace event is selected.

The comparison can be exported as JSON. **Record in lifecycle audit trail** appends a reviewer-attributed evidence event to the existing local reviewer sidecar at the submission's `.open-ectd-validator` sibling location. It records the comparison ID, document hashes, lifecycle references and summary. It does not modify the PDF, eCTD package, validation findings or reviewer dispositions, and it never automatically marks a finding Resolved or Accepted.

**Important limits:** PDF analysis uses the embedded text layer only. There is no OCR, visual pixel comparison, semantic table-cell reconstruction, signature verification or PDF/A conformance check. Heading and table detection are heuristic candidates; extracted text order can differ from visual reading order. Encrypted PDFs are reported as not comparable, and documents without extractable text are reported as text-layer unavailable rather than as unchanged. A text difference is evidence for reviewer assessment, not a determination of clinical significance, regulatory impact, document equivalence or authority acceptance. This first implementation compares PDF files only; other document formats are not silently coerced into PDF analysis.

### Page-by-page comparison and structured PDF tables

The Document Content Intelligence workflow now includes a **Page-by-page** view that aligns pages by ordinal position and reports unchanged, changed, added, removed and text-unavailable pages. Each page row shows original and replacement text with page-specific line-change details. Page alignment is positional: inserting a page can shift later comparisons, so reviewers should verify the page context when page counts differ.

A **Structured tables** view uses the optional `pdfplumber` dependency (included in the `documents` extra) to extract table candidates into rows and cells. It reports added, removed and modified table candidates and identifies changed cell coordinates with original/replacement values. Install document support with `pip install -e ".[documents]"` (or the development extra used by the project). If `pdfplumber` is unavailable or extraction fails, the report records that status rather than implying there are no tables.

Table extraction is layout-based, not guaranteed semantic reconstruction. It may miss borderless or complex tables, split/merge cells incorrectly, or assign a different extraction index after layout changes. Table matching currently uses page number and extraction order. Page-level text comparison uses embedded text only; scanned/image-only pages remain unassessed without OCR. These views preserve the same comparison ID and optional eCTD v3.2.2 Replace-event linkage, and reviewer evidence continues to be appended to the existing local audit sidecar.


### Document Change Impact Intelligence

The PDF comparison workflow can generate a **Change impact** assessment from the same comparison evidence and optional eCTD v3.2.2 Replace-event link. It provides:

- Candidate CTD module mapping from the lifecycle href, modified-file reference and document paths.
- Candidate CTD section references detected in changed text and paths, with the lexical mapping basis shown.
- Correlation with the current validation report's findings using exact document-path or shared-module matches.
- Reviewer-oriented HTML export and an embedded JSON assessment.
- A lifecycle audit event that retains the impact-assessment ID, candidate module IDs and correlated-finding count when comparison evidence is recorded.

The mapping is intentionally conservative. A module path indicates a likely dossier location, while a section number found in text may be a citation rather than the document's actual section. Finding correlation does not prove causality. The report preserves unmapped evidence and clearly identifies the matching basis. It does not determine regulatory significance, clinical or scientific impact, legal applicability, severity, compliance, remediation or authority acceptance. Reviewer confirmation against the applicable product, authority, specification and submission context is required.


## Regulatory Impact Review Workspace

Candidate impact assessments can be sent to a shared, local review registry outside individual submission packages. The workspace supports:

- One review item per candidate CTD module/section, with a separate unmapped item when no candidate location is identified.
- Project, product, application and authority metadata for cross-application tracking.
- Review statuses: Pending, In Review, Confirmed, Rejected, Deferred and Needs More Information.
- Assignment to an owner, reviewer attribution and written rationale. Confirmed and Rejected decisions require both a reviewer and a non-empty rationale.
- Evidence attachments with title, original file path, file size and SHA-256 fingerprint. Evidence files are not copied or modified.
- Append-only operational audit events for imports, decision/assignment changes and evidence additions.
- Idempotent assessment imports, preventing duplicate review items when the same assessment is imported again.
- Portfolio summaries by application/project and review status.

The registry is user-local and should be backed up with the user's other application data. Evidence file paths refer to the original local files; moving or deleting those files can break access, although their recorded hashes remain. The audit trail is an operational record, not a cryptographically tamper-proof ledger. Confirmed/Rejected records are reviewer decisions about candidate mapping only, not regulator determinations, compliance conclusions or proof of clinical/scientific impact. Revisions to decisions remain auditable rather than deleting prior events.


## Regulatory Impact Review Workspace and Portfolio Dashboard

Candidate document-change impact assessments can be imported into a local review registry at `~/.open-ectd-validator/impact-reviews/registry.json`, outside submission packages. Each candidate module/section becomes an individually tracked review item associated with project, product, application, authority, source assessment and lifecycle evidence. Re-importing the same candidate is idempotent within the same project/product/application/authority scope.

The **Regulatory Impact Review Workspace** supports Pending, In Review, Confirmed, Rejected, Deferred and Needs More Information states; owner assignment; reviewer and rationale capture; evidence-file references with SHA-256 fingerprints; and append-only operational audit events. Confirmed and Rejected decisions require a named reviewer and documented rationale. Evidence files remain at their original locations; the registry stores their path and fingerprint rather than copying or modifying them.

The **Regulatory Impact Portfolio Dashboard** aggregates review workload across applications and authorities. It provides:
- Portfolio totals for active, confirmed, rejected and overdue-by-age review items.
- Application-level review totals and status distribution.
- CTD module and candidate-section distribution.
- Owner workload counts and unassigned review visibility.
- Filters for project, authority, review status and owner.
- A filtered, self-contained HTML portfolio export.
- Audit-event and reviewer-decision counts.

The default overdue indicator uses a configurable 72-hour operational age threshold measured from the review item's `created_at` timestamp. It is not a regulatory deadline or submission due-date calculation. Items without a parseable creation timestamp are not classified as overdue. Reviewer workload is not a performance ranking, and reviewer-confirmed/rejected decisions are not regulatory authority determinations.

The registry is local to the current user profile. It is not a multi-user database or concurrent collaboration service. Back up the registry and any referenced evidence files using the organization's records-management process. The audit trail is operational history, not a cryptographically tamper-proof record. No original eCTD submission files are changed by this workflow.


## Regulatory Change-to-Submission Traceability

The **Regulatory Change-to-Submission Traceability** workspace links a regulatory specification comparison to explicit project, product, application, authority and document-version records. Import a specification comparison JSON produced by the Regulatory Specification Comparator, identify the source authority/title and version pair, then create one or more application/document links.

The local registry is stored at `~/.open-ectd-validator/traceability/registry.json`, outside eCTD submission packages. It preserves:
- Source comparison ID, old/new source document SHA-256 fingerprints, filenames, candidate criterion identifiers, semantic classifications and comparison summary.
- Authority, source title/reference, old and new source versions, and candidate effective date.
- Project/product/application/authority mapping and document ID/path, old/new document versions, eCTD sequence and lifecycle operation.
- Links to existing impact-review IDs, reviewer applicability decisions, rationale, owner and target date.
- Implementation evidence references, evidence type, outcome, recorder, optional local file path and SHA-256 fingerprint.
- Append-only operational audit events for registration, application linking, reviewer decisions, implementation status and evidence records.

Applicability decisions are Pending, Applicable, Not Applicable or Needs Assessment. A final Applicable/Not Applicable decision requires a reviewer and written rationale. Effective dates are stored as candidates and remain unverified until a reviewer confirms them against the controlling source. Implementation states are Not Assessed, Not Applicable, Planned, In Progress, Implemented and Verified. Verified requires a reviewer rationale and at least one recorded passing/verified evidence item. Evidence files are not copied or changed; only their location and fingerprint are recorded.

The traceability matrix reports regulatory changes, linked applications/documents, document versions, review decision, implementation owner/status and evidence count. Filters are available in the engine API, and a self-contained HTML report can be exported. Registry writes use an atomic temporary-file replacement. Re-importing the same source comparison is idempotent by comparison/source fingerprint; repeated application/document links are deduplicated.

This is a local single-user registry, not a concurrent multi-user collaboration platform. Audit history is operational and not tamper-proof. User-entered document versions do not prove deployed content identity unless corroborated by evidence. A link does not establish legal applicability, regulatory impact, a deadline or authority acceptance. Verified implementation is a reviewer workflow state, not regulator approval. No source specification or eCTD package is modified.


### ICH Study Tagging File (STF) DTD validation

The desktop validator can optionally validate conventionally named `stf-*.xml` documents beneath detected four-digit sequence folders against a separately selected local ICH STF DTD. STF validation is intentionally separate from the eCTD backbone `index.xml` DTD check.

The currently supported reference package is **ICH STF DTD 2.2**, listed by FDA for eCTD v3.2.2 submissions. The ICH STF specification describes the `ectd:study` root, the `dtd-version` attribute, and the `stf-<study-id>.xml` naming convention. The published MD5 for the ICH STF DTD is `0972c10a4dadf3df5d2f41b2026a4a5c`; the validator reports whether the selected DTD file matches this digest. The FDA standards table separately lists the backbone specification 3.2.2, STF specification 2.6.1, and ICH-STF DTD 2.2. The current FDA validation criteria include STF version consistency criteria 1765 and 1782.

Implemented checks:
- Local DTD validation for detected `stf-*.xml` files only. Ordinary XML files are not assumed to be STF documents.
- Offline-only DTD loading with local companion-module checks. Network DTD references and dependencies escaping the selected package are rejected.
- DTD package checksum provenance against the published ICH digest.
- An independent version metadata pre-check comparing the STF XML `dtd-version` with the referencing backbone leaf's `version` attribute.
- Informational coverage when no conventionally named STF files are detected. STF absence is not automatically treated as an error because applicability is regional and submission-specific. The ICH STF specification describes STF as required for applicable US study submissions, not required in Europe, and not allowed in Japan; always apply the current regional guidance.

To run it, select the **ICH STF DTD v2.2** separately in the desktop application. Keep its companion files in their original relative locations. The ICH backbone DTD and STF DTD are distinct packages and must not be interchanged.

**Limitations:** the current STF adapter targets DTD 2.2 and the documented filename convention. It does not implement every FDA STF validation criterion, all regional applicability rules, the STF controlled-vocabulary catalogue, or a complete cross-document study-tag consistency engine. The leaf-version comparison is a conservative metadata pre-check, not a complete implementation of FDA criteria 1765/1782. No submission content is changed.


### ICH v4.0 Appendix 2 rule execution and v1.7 verification

The repository now includes a declarative catalogue of all **85 unique validation rule identifiers** in Appendix 2 of the ICH Implementation Guide v1.7. The catalogue records each rule's category, title, printed guide page, evaluator, applicability and implementation status. See [the full rule-by-rule coverage matrix](docs/ICH_V4_0_V1_7_APPENDIX_2_COVERAGE.md).

Current catalogue distribution:
- 44 implemented checks.
- 9 partial checks, where executable pre-check logic does not establish the complete normative condition or full package context.
- 11 checks requiring regional vocabulary or implementation configuration.
- 8 checks requiring application or cross-sequence history.
- 10 package checks that execute when the complete submission package root is supplied.
- 1 check requiring a selected local ICH schema package.
- 2 not yet implemented checks.

The desktop v4.0 message workspace reports executed, skipped and partial rule IDs. The write_v4_rule_coverage_reports API exports JSON, Markdown and CSV coverage reports. Rule failures are reported as errors because Appendix 2 states that a submission unit failing one or more message validation criteria is returned for correction and resubmission.

The supplied official ICH-linked v1.7 ZIP was inspected on 2026-12-12:
- Implementation Guide PDF v1.7, 139 pages.
- 21 XSD files in the schema package.
- multicacheschemas/PORP_IN000001UV.xsd compiled successfully with the local-only schema loader.
- A schema-valid XML fixture passed; a negative fixture with an invalid fixed ITSVersion value was rejected.
- Archive, PDF and schema-inventory SHA-256 fingerprints are recorded in profiles/ectd_v4_0_package_manifest.yaml.

The archive itself is not bundled in this repository. To rerun the real-package integration test, extract the official ICH v1.7 ZIP, set OPEN_ECTD_ICH_V4_SCHEMA_ROOT to the extracted ICH_eCTD_v4_SchemaFiles directory, and run the test suite. Without that environment variable, the integration test is skipped; CI continues to use controlled test schemas for its normal regression suite. The local fingerprints document the inspected artefact but do not independently authenticate its provenance.

History-dependent rule execution now includes:
- eCTD4-014 and eCTD4-015: initial sequence and sequence uniqueness within an application.
- eCTD4-025 and eCTD4-026: Context of Use group matching and prior-active relationship checks.
- eCTD4-068: Keyword Definition display-name consistency across application history.
- eCTD4-076: Document Reference resolution across the supplied message history.
- eCTD4-080: suspension requires a previously submitted active Context of Use.
- Multi-message regression manifests can test valid replacement, invalid Context Group changes, unresolved links and sequence collisions against a selected schema release.

Rules requiring full regional code inventories, v3.2.2 transition mapping (eCTD4-078) and complete message-header regional OID configuration remain conditional or unsupported. The Appendix 2 catalogue is harmonized ICH scope only; regional Module 1 requirements remain separate.

Primary references:
- ICH, [Study Tagging File Specification and Related Files](https://admin.ich.org/page/study-tagging-file-specification-and-related-files) (published DTD checksum and package files).
- ICH, [The eCTD Backbone Files Specification for Study Tagging Files v2.6.1](https://admin.ich.org/sites/default/files/inline-files/STFV2-6-1_0.pdf) (STF structure and naming convention).
- FDA, [eCTD Submission Standards for eCTD v3.2.2 and Regional M1](https://www.fda.gov/drugs/electronic-regulatory-submission-and-review/ectd-submission-standards-ectd-v322-and-regional-m1) (current supported package versions).
- FDA, [Specifications for eCTD Validation Criteria, version 4.7](https://www.fda.gov/media/87056/download) (STF criteria 1765 and 1782).


### v3.2.2 sequence integrity and official package baseline

The generic v3.2.2 inspection now checks that each leaf href is package-relative, remains inside its own sequence folder, does not traverse a symbolic link, and resolves to an existing file. Where a leaf declares `checksum` and `checksum-type`, the current verifier validates MD5 values against the referenced file. Unknown algorithms are reported as unverified rather than guessed. Missing checksum metadata is surfaced as a warning for review. The existing per-sequence `index-md5.txt` check remains separate and verifies the checksum of `index.xml`.

The version inventory is maintained in [`profiles/fda_ectd_3_2_2_package_manifest.yaml`](profiles/fda_ectd_3_2_2_package_manifest.yaml). It records the FDA v3.2.2 baseline checked on 2026-12-12, including the ICH backbone specification 3.2.2 and DTD 3.2, STF specification 2.6.1 and DTD 2.2, FDA US Regional DTD 3.3, Regional M1 specification 2.6, FDA Validation Criteria 4.7, Technical Conformance Guide 1.9, File Format Specification 9.3, PDF Specifications 4.1, Transmission Specifications 2.0, CTOC 2.3.5 and Valid Values 6.0. Published MD5 digests are recorded only for resources for which the standards body publishes a digest.

The manifest is a traceable reference snapshot, not an automatic regulatory update service and not a bundled package. DTD validation still requires the user to select the correct official local package and its companion files. The manifest's presence does not mean every listed resource is executable or fully validated by this application.


The sequence integrity layer also reports missing `index-md5.txt` files as review warnings, verifies leaf-declared MD5 checksums where supplied, and identifies unreferenced files in CTD module folders as **informational orphan candidates**. Orphan candidates are not errors: some support files or region-specific artefacts may require contextual review. The inventory deliberately does not label every unreferenced file in the entire sequence as invalid, and it does not claim that MD5 provides authenticity or tamper-proof security.


## eCTD v4.0 harmonized message schema and controlled-vocabulary workbench

The v4.0 path is deliberately separate from v3.2.2. It does not parse v3 `index.xml`, leaf elements, four-digit sequence folders, STF files, or v3 lifecycle attributes.

### Local ICH message schema package

The **eCTD v4.0 Package Workbench** is available from the desktop application. Select the extracted official ICH schema package, preserving the directory names in the archive. The v1.7 archive inspected here contains `coreschemas/` and `multicacheschemas/`; the package inspector accepts either `schema/` or `multicacheschemas/` as the message-schema directory. The workbench inventories local XSD files, allows the operator to select the appropriate message entry-point schema, and validates a selected XML message against it.

Schema imports and includes are resolved locally within the selected package directory. Network references, absolute paths, missing dependencies, and paths escaping the package are rejected. The validator does not guess which XSD is the correct entry point: that selection must be made using the official package documentation and message type. A successful result means only that the selected XML message validates against the selected harmonized XSD. It does not validate regional Module 1, all business rules, controlled-vocabulary semantics, document references, or a complete eCTD submission.

### Versioned Genericode controlled vocabularies

The workbench can import a local OASIS Genericode CodeList file. The operator explicitly supplies:
- Vocabulary identifier and release version.
- The exact Genericode `ColumnRef` used for codes.
- An optional `ColumnRef` used for labels.

The importer preserves codes and labels, rejects duplicate codes, blocks external entity/network resolution, and records the source filename and SHA-256 fingerprint. Multiple versions of the same vocabulary can coexist. Code validation must specify the required version when more than one is loaded; the registry never silently substitutes a different release. Imported vocabularies remain in the current workbench session and source packages are not modified.

The initial ICH reference baseline is tracked in [`profiles/ectd_v4_0_package_manifest.yaml`](profiles/ectd_v4_0_package_manifest.yaml): ICH Implementation Guide Package v1.7, ICH Controlled Vocabulary Package v1.0.3, and ICH Code List v7.0. The manifest also records separate FDA and EU regional package versions for planning. Those regional packages are not loaded as if they were harmonized ICH resources.

### Regulatory boundaries and version management

ICH publishes the harmonized schema files with the Implementation Guide Package and requires the original schema folder structure to be preserved. The v1.7 ZIP inspected for this project uses `coreschemas/` and `multicacheschemas/`, although the ICH webpage describes the second directory generically as `schema`. The ICH Controlled Vocabulary Package is separate and includes Genericode files. Use the exact package release that applies to the target authority and submission date.

As of the checked baseline:
- ICH Implementation Guide v1.7 and Controlled Vocabulary Package v1.0.3 were endorsed in June 2026; the ICH Code List is v7.0.
- FDA Regional eCTD v4.0 Module 1 IG v1.9 and Regional CV package v1.2 have support beginning 2026-09-28.
- EU eCTD v4.0 IG v1.3 (December 2026) is identified by EMA as a draft; EU Controlled Vocabularies v4 were published in December 2026. EU validation criteria v1.1 are final.

The harmonized ICH schema and CV packages are not a substitute for authority-specific regional requirements. The current workbench provides executable local schema validation and explicit Genericode code-list loading; it does not yet implement Context of Use graph semantics, complete message-level business validation, FDA Regional M1 rules, EU Regional M1 rules, or full eCTD v4.0 validation criteria. See the versioned reference profiles for their implementation status.

### eCTD v4.0 message parsing, Context of Use intelligence and lifecycle

The next v4.0 layer maps the published HL7 RPS message hierarchy into the v4 domain model. The parser reads the message identifier, application and submission-unit identifiers, sequence number, Context of Use identifiers, code/codeSystem, status, priority, related Context of Use references, application-scoped Keyword Definitions and coded display-name values, Document References, and Document metadata including title, media type, language, file reference and integrity-check metadata. XML parsing is local and hardened against external entities and network access.

The parser is intentionally separate from schema validation. Use validate_and_parse_v4_message(...) to select a local official XSD entry point, enforce an exact declared ICH Implementation Guide release, validate the XML and then map the message. A parsed message is not automatically a schema-valid or regionally valid message. The desktop **Analyze eCTD v4.0 messages and Context of Use** workspace supports selecting multiple submissionunit.xml files, validates each against the selected XSD, orders valid messages by sequence number, and displays document relationships, lifecycle events, reuse links and vocabulary findings.

The relationship analyser checks:
- Missing and duplicate Context of Use identifiers.
- Active Context of Use elements without a Document Reference.
- Suspended Context of Use elements that still carry a Document Reference.
- Unresolved Document Reference identifiers across the ordered message history.
- Duplicate Document identifiers, unreferenced declared Documents, duplicate/self Related Context of Use links.
- Context of Use code/codeSystem metadata gaps.

The lifecycle analyser is v4-specific. It treats lifecycle operations as changes to Context of Use, not to Document entities:
- A Context of Use can be suspended by submitting its existing identifier with statusCode="suspended".
- A replacement Context of Use identifies a previously submitted active Context of Use through relatedContextOfUse. Suspended and obsolete Context of Use identifiers are not valid replacement targets.
- Replacement preserves the Context of Use code/codeSystem and keyword combination.
- One-to-one, one-to-many and many-to-one replacement relationships are represented by explicit related identifiers; the engine also supports many-to-many references.
- Suspended or obsolete Context of Use identifiers cannot be reactivated.
- Document identifiers can be reused by multiple Context of Use elements and across supplied submission-unit history.
- v3.2.2 forward-compatibility Leaf References are recognized as external legacy identifiers and reported for review rather than misclassified as missing v4.0 records. Full verification requires the originating v3.2.2 dossier history.

The vocabulary field mapping profile is profiles/ectd_v4_0_vocabulary_field_mappings.yaml. It pins the ICH Context of Use field to Code List version 6 and the Keyword Definition Type field to version 4, both under CV Package v1.0.3 / workbook v7.0. The package-level manifest and field map are profiles/ectd_v4_0_cv_package_manifest.yaml and profiles/ectd_v4_0_cv_field_mappings.yaml. These per-list versions must not be confused with the workbook's overall version 7.0.

**Regression coverage:** tests exercise the RPS message structure, identifier and document parsing, missing/duplicate/dangling relationships, suspension, replacement, invalid context-group changes, document reuse and exact-release vocabulary validation. The reusable run_v4_regression_suite(...) API reads a YAML fixture manifest pinned to an ICH IG release, validates positive and negative fixtures against a selected local XSD, and checks expected relationship-rule IDs. The selected release must match the manifest. The schema inventory is fingerprinted, but its hash does not authenticate package provenance. The repository does not bundle ICH schema or Genericode packages. To test against a real official release, supply the locally downloaded ICH v1.7 schema package and exact message entry-point XSD. Test fixtures in this repository are implementation regression fixtures, not regulator-issued sample submissions.

**Scope boundary:** the ICH package defines the harmonized message for Modules 2–5 and requires regional Module 1 implementation guides for a complete submission. This layer does not implement FDA/EMA regional business rules, complete ICH Appendix 2 validation criteria, full dossier-wide document-content equivalence, or authority acceptance. The parser records relative file references as supplied; safe package-root resolution and file/checksum verification remain separate validation steps.

Primary references:
- ICH, [eCTD v4.0 Implementation Guide Package v1.7 and Controlled Vocabulary Package v1.0.3](https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v4-0/).
- ICH, [eCTD v4.0 Support Documentation](https://admin.ich.org/sites/default/files/inline-files/eCTDv4_0_SupportDocumentation_v1_6_0.pdf), sections on Context of Use, Document Reference, lifecycle and reuse.
- FDA, [eCTD v4.0 standards and Regional Module 1 resources](https://www.fda.gov/drugs/electronic-regulatory-submission-and-review/ectd-submission-standards-ectd-v40-and-regional-m1).


### ICH eCTD v4.0 Controlled Vocabulary Package v1.0.3

The official ICH CV package v1.0.3 was inspected from the operator-provided ZIP. The package contains the Code List workbook v7.0 and a nested Genericode archive. The importer in open_ectd_validator.v4.ich_cv_package reads the nested archive locally, validates its expected inventory, and registers each Genericode CodeList using its embedded ShortName, Version, CanonicalVersionUri, code values and status metadata. It does not infer a code system from a code value or silently substitute another release.

Package inventory verified from the supplied archive:
- 10 Genericode code lists, including 8 OID-bearing lists and 2 lists without a message code-system OID.
- 381 total code entries: 379 Active and 2 Retired.
- Current list versions: Context of Use 6; Document Type 4; Duration 2; Keyword Definition Type 4; Route of Administration 2; Species 2; Type of Control 2; Study Group Order 2; Context of Use Status 2; XML Types 2.
- SHA-256 fingerprints for the uploaded package, workbook, nested Genericode archive and each code-list XML are recorded in profiles/ectd_v4_0_cv_package_manifest.yaml. The uploaded ZIP fingerprint is an artifact fingerprint, not an ICH-published checksum.

To execute the package-backed checks, select the local CV ZIP using **Choose ICH CV package ZIP** in the eCTD v4.0 Message Intelligence workspace, or pass it to validate_v4_ich_rules(..., cv_package_file="path/to/eCTD_v4.0_CV_Package_v1.0.3_0.zip"). The package path is optional. Without it, vocabulary-dependent checks remain conditional and are not silently treated as passed. With it, the current implementation executes ICH OID-matched vocabulary checks for Context of Use, Keyword Definition Type, ICH-coded Context of Use keywords and coded Keyword Definition values, plus code active/retired status checks. Package version and SHA-256 are attached to the rule-engine result.

**Current boundaries:** eCTD4-032 is limited to ICH code systems identified by OID; regional and sender-defined vocabularies still require their own profile. eCTD4-070 and eCTD4-071 remain unimplemented because the workbook's required/optional Context of Use heading-to-keyword matrix has not yet been converted into an executable evaluator. The Study Group Order code-system exception is represented separately. The package does not supply regional Module 1 vocabularies, and importing it alone does not establish complete v4.0 validation coverage.
