# ICH eCTD v4.0 Appendix 2 Rule Coverage

- **Source:** ICH eCTD v4.0 Implementation Guide v1.7, Appendix 2 (printed pages 112–124)
- **Release verification:** verified against the official ICH-linked v1.7 package inspected on 2026-12-12
- **Total catalogue entries:** 85

## Coverage by implementation status

| Status | Rules |
|---|---:|
| `implemented` | 44 |
| `not_implemented` | 2 |
| `partial` | 9 |
| `requires_history` | 8 |
| `requires_regional_data` | 11 |
| `requires_schema_package` | 1 |
| `requires_submission_root` | 10 |

## Rule-by-rule inventory

| Rule ID | Category | Criterion | Guide page | Status | Applicability |
|---|---|---|---:|---|---|
| `eCTD4-001` | Schema | Message is well-formed XML 1.0 | 112 | `implemented` | all messages |
| `eCTD4-002` | Schema | Message validates against selected ICH RPS schema | 112 | `requires_schema_package` | selected official local ICH schema package |
| `eCTD4-003` | Schema | Submission Unit identifier required | 112 | `implemented` | all messages |
| `eCTD4-004` | Business Rule | Submission Unit root is UUID | 112 | `implemented` | all messages |
| `eCTD4-005` | Business Rule | One submissionUnit per message | 112 | `implemented` | all messages |
| `eCTD4-006` | Schema | Submission Unit code required | 113 | `implemented` | all messages |
| `eCTD4-007` | Business Rule | Submission Unit code valid for region | 113 | `requires_regional_data` | regional vocabulary |
| `eCTD4-008` | Business Rule | Submission Unit code system required | 113 | `implemented` | all messages |
| `eCTD4-009` | Schema | Submission Unit code system OID valid | 113 | `partial` | OID registry and regional configuration |
| `eCTD4-010` | Business Rule | Submission Unit status active | 113 | `implemented` | all messages |
| `eCTD4-011` | Business Rule | Submission Unit contains Context of Use | 113 | `implemented` | all messages |
| `eCTD4-012` | Business Rule | Sequence Number required | 113 | `implemented` | all messages |
| `eCTD4-013` | Business Rule | Sequence Number range | 113 | `implemented` | all messages |
| `eCTD4-014` | Business Rule | Initial Sequence Number is one | 113 | `requires_history` | application history |
| `eCTD4-015` | Business Rule | Sequence Number unique in application | 114 | `requires_history` | application history |
| `eCTD4-016` | Business Rule | Sequence Number has one value for the Submission element | 114 | `implemented` | all messages |
| `eCTD4-017` | Schema | Context of Use priority required | 114 | `implemented` | all messages |
| `eCTD4-018` | Business Rule | Context of Use priority range | 114 | `implemented` | all messages |
| `eCTD4-019` | Schema | Context of Use priority has one value | 114 | `implemented` | all messages |
| `eCTD4-020` | Schema | Context of Use identifier required | 114 | `implemented` | all messages |
| `eCTD4-021` | Schema | Context of Use identifier unique format | 114 | `implemented` | all messages |
| `eCTD4-022` | Schema | Context of Use status required | 115 | `implemented` | all messages |
| `eCTD4-023` | Schema | Context of Use status value | 115 | `implemented` | all messages |
| `eCTD4-024` | Schema | Related Context of Use identifier required | 115 | `implemented` | all messages |
| `eCTD4-025` | Business Rule | Related Context of Use context group matches | 116 | `requires_history` | application history and forward compatibility mapping |
| `eCTD4-026` | Business Rule | Related Context of Use references prior active context | 116 | `requires_history` | application history and regional forward compatibility |
| `eCTD4-027` | Business Rule | Active Context of Use has Document Reference | 116 | `implemented` | all messages |
| `eCTD4-028` | Schema | Suspended Context of Use has no Document Reference | 116 | `implemented` | all messages |
| `eCTD4-029` | Schema | Keyword code required | 117 | `implemented` | all messages |
| `eCTD4-030` | Schema | Keyword code system required | 117 | `implemented` | all messages |
| `eCTD4-031` | Business Rule | Keyword code system valid OID | 117 | `partial` | all messages |
| `eCTD4-032` | Business Rule | Keyword code valid in vocabulary or definition | 117 | `requires_regional_data` | exact external vocabulary or application keyword definitions |
| `eCTD4-033` | Schema | Submission identifier required | 118 | `implemented` | all messages |
| `eCTD4-034` | Schema | Submission code required | 118 | `implemented` | all messages |
| `eCTD4-035` | Business Rule | Submission code valid for region | 118 | `requires_regional_data` | regional vocabulary |
| `eCTD4-036` | Schema | Submission code system required | 118 | `implemented` | all messages |
| `eCTD4-037` | Business Rule | Submission code system valid regional OID | 118 | `partial` | regional OID registry |
| `eCTD4-038` | Schema | Application identifier required | 118 | `implemented` | all messages |
| `eCTD4-039` | Schema | Application code required | 118 | `implemented` | all messages |
| `eCTD4-040` | Business Rule | Application code valid | 118 | `requires_regional_data` | regional vocabulary |
| `eCTD4-041` | Schema | Application code system required | 118 | `implemented` | all messages |
| `eCTD4-042` | Business Rule | Application code system valid OID | 119 | `partial` | OID registry |
| `eCTD4-043` | Schema | Document identifier required | 119 | `implemented` | all messages |
| `eCTD4-044` | Business Rule | Document identifier valid | 119 | `not_implemented` | all messages |
| `eCTD4-045` | Business Rule | Document identifier root UUID | 119 | `implemented` | all messages |
| `eCTD4-046` | Business Rule | Document identifier unique | 119 | `implemented` | all messages |
| `eCTD4-047` | Business Rule | Document title required | 119 | `implemented` | all messages |
| `eCTD4-048` | Business Rule | Document checksum required | 119 | `implemented` | all document additions except title-only update |
| `eCTD4-049` | Business Rule | Document checksum valid | 120 | `partial` | SHA256 syntax pre-check only; byte comparison is eCTD4-064 |
| `eCTD4-050` | Business Rule | Document path required | 120 | `implemented` | all document additions except title-only update |
| `eCTD4-051` | Business Rule | Document path exists | 120 | `requires_submission_root` | selected submission package root |
| `eCTD4-052` | Business Rule | Keyword Definition code is required | 121 | `implemented` | all messages |
| `eCTD4-053` | Business Rule | Keyword Definition code has a valid value | 121 | `requires_regional_data` | exact ICH vocabulary release |
| `eCTD4-054` | Business Rule | Keyword Definition value code is required | 121 | `implemented` | all messages |
| `eCTD4-055` | Business Rule | Keyword Definition value code has a valid value | 121 | `requires_regional_data` | exact ICH or regional vocabulary release |
| `eCTD4-056` | Business Rule | Keyword Definition value is required | 121 | `implemented` | all messages |
| `eCTD4-057` | Business Rule | Keyword Definition value has exactly one item | 121 | `implemented` | all messages |
| `eCTD4-058` | Business Rule | Keyword Definition display name is required | 121 | `implemented` | all messages |
| `eCTD4-059` | Business Rule | Submission Unit file named submissionunit.xml exists | 122 | `requires_submission_root` | selected submission package root |
| `eCTD4-060` | Business Rule | sha256.txt checksum file exists | 122 | `requires_submission_root` | selected submission package root |
| `eCTD4-061` | Business Rule | Only one Submission Unit file is allowed | 123 | `requires_submission_root` | selected submission package root |
| `eCTD4-062` | Business Rule | Submission Unit checksum file value is valid | 123 | `requires_submission_root` | selected submission package root |
| `eCTD4-063` | Business Rule | Submission Unit file is in the sequence number folder | 123 | `requires_submission_root` | selected submission package root |
| `eCTD4-064` | Business Rule | Document checksum value is valid | 123 | `requires_submission_root` | selected submission package root and SHA256 files |
| `eCTD4-065` | Business Rule | File name length is met | 123 | `requires_submission_root` | selected submission package root |
| `eCTD4-066` | Business Rule | Folder name length is met | 123 | `requires_submission_root` | selected submission package root |
| `eCTD4-067` | Business Rule | Folder path length is met | 124 | `partial` | selected submission package root; first-level regional folder inclusion is not yet independently resolved |
| `eCTD4-068` | Business Rule | Keyword Definition display name matches previously submitted value | 121 | `requires_history` | application history |
| `eCTD4-069` | Business Rule | Unassociated file found | 124 | `not_implemented` | complete regional package inventory |
| `eCTD4-070` | Business Rule | Required keywords for a Context of Use code are included | 117 | `requires_regional_data` | exact ICH and regional heading-to-keyword mapping |
| `eCTD4-071` | Business Rule | Keyword Type is valid for the Context of Use heading | 117 | `requires_regional_data` | exact ICH and regional heading-to-keyword mapping |
| `eCTD4-072` | Business Rule | Each Keyword Type is used only once per Context of Use | 117 | `implemented` | all messages |
| `eCTD4-073` | Business Rule | Study Id and Study Title keyword definition follows the required format | 122 | `implemented` | ich_keyword_type_8 |
| `eCTD4-074` | Business Rule | Folder path contains only allowable special characters | 124 | `requires_submission_root` | selected submission package root |
| `eCTD4-075` | Business Rule | Context of Use code valid for code system | 115 | `requires_regional_data` | exact controlled vocabulary release |
| `eCTD4-076` | Business Rule | Context of Use Document Reference resolves | 116 | `requires_history` | complete v4 document and v3.2.2 forward compatibility history |
| `eCTD4-077` | Business Rule | Submission identifier is UUID | 118 | `implemented` | all messages |
| `eCTD4-078` | Business Rule | Keyword Definition exists and matches v3.2.2 value | 122 | `requires_history` | v3.2.2 transition mapping history |
| `eCTD4-079` | Business Rule | Controlled vocabulary code value is active | 112 | `requires_regional_data` | exact ICH or regional controlled vocabulary release |
| `eCTD4-080` | Business Rule | Suspended Context of Use previously existed and was active | 115 | `requires_history` | prior sequence and forward compatibility history |
| `eCTD4-081` | Business Rule | Context of Use code system is a valid OID | 115 | `partial` | OID syntax only; registered-code-system membership requires a source inventory |
| `eCTD4-082` | Business Rule | Every new Document identifier is referenced by a Context of Use | 120 | `partial` | current-message linkage pre-check; prior-document state requires history |
| `eCTD4-083` | Business Rule | Keyword Definition code system is a valid OID | 122 | `partial` | OID syntax and registered code-system inventory |
| `eCTD4-084` | Business Rule | Message Header contains valid ICH and Regional IG OID values | 124 | `requires_regional_data` | selected ICH and regional implementation guide configuration |
| `eCTD4-085` | Business Rule | Document updateMode R is not combined with document content attribute updates | 120 | `implemented` | document update messages |

## Interpretation

A status of `implemented` means the repository has an executable check for the stated criterion within its documented scope. `partial` means a pre-check is executable but a full normative, history or package-context component remains outstanding. `requires_history`, `requires_regional_data`, `requires_schema_package` and `requires_submission_root` indicate conditional checks. `not_implemented` indicates no executable check yet. These labels do not represent regulator approval or complete validation coverage. Regional Module 1 requirements remain separate.
