"""Independent eCTD v4.0 infrastructure.

This package deliberately does not import or reuse v3.2.2 validators.
Authority-specific regulatory rules remain separate from the harmonized
ICH message schema and controlled-vocabulary packages.
"""

from .coverage import (
    build_v4_rule_coverage_report,
    render_v4_rule_coverage_markdown,
    write_v4_rule_coverage_reports,
)
from .ich_cv_package import (
    ICHCVFinding,
    ICHCVPackage,
    load_ich_cv_package,
    validate_ich_cv_message,
)
from .controlled_vocabulary import (
    V4VocabularyRegistry,
    Vocabulary,
    VocabularyFinding,
    import_genericode,
)
from .lifecycle import (
    V4Finding,
    V4LifecycleEvent,
    V4LifecycleResult,
    V4RelationshipResult,
    analyze_v4_lifecycle,
    analyze_v4_relationships,
    validate_v4_history_rules,
)
from .package_validation import (
    V4PackageFinding,
    validate_v4_submission_package,
)
from .message_parser import (
    parse_v4_message,
    validate_and_parse_v4_message,
)
from .rule_engine import (
    V4RuleDefinition,
    V4RuleEngineResult,
    V4RuleFinding,
    load_v4_rule_catalog,
    validate_v4_ich_rules,
)
from .regression import (
    V4RegressionCaseResult,
    V4RegressionSuiteResult,
    run_v4_regression_suite,
)
from .models import (
    V4ContextOfUse,
    V4DocumentReference,
    V4Identifier,
    V4KeywordDefinition,
    V4KeywordValue,
    V4Message,
    V4SubmissionUnit,
)
from .schema import (
    V4SchemaPackage,
    inspect_schema_package,
    load_v4_schema,
    validate_v4_message,
    validate_v4_message_with_package,
)
from .vocabulary_mapping import (
    V4VocabularyFieldMapping,
    V4VocabularyValidationFinding,
    load_v4_vocabulary_field_mappings,
    validate_v4_message_vocabularies,
)

__all__ = [
    "ICHCVFinding",
    "ICHCVPackage",
    "load_ich_cv_package",
    "validate_ich_cv_message",
    "V4ContextOfUse",
    "V4DocumentReference",
    "V4Finding",
    "V4Identifier",
    "V4KeywordDefinition",
    "V4KeywordValue",
    "V4LifecycleEvent",
    "V4LifecycleResult",
    "V4Message",
    "build_v4_rule_coverage_report",
    "render_v4_rule_coverage_markdown",
    "write_v4_rule_coverage_reports",
    "V4PackageFinding",
    "V4RelationshipResult",
    "V4RegressionCaseResult",
    "V4RuleDefinition",
    "V4RuleEngineResult",
    "V4RuleFinding",
    "V4RegressionSuiteResult",
    "V4SchemaPackage",
    "V4SubmissionUnit",
    "V4VocabularyFieldMapping",
    "V4VocabularyRegistry",
    "V4VocabularyValidationFinding",
    "Vocabulary",
    "VocabularyFinding",
    "analyze_v4_lifecycle",
    "analyze_v4_relationships",
    "validate_v4_history_rules",
    "import_genericode",
    "inspect_schema_package",
    "load_v4_schema",
    "load_v4_rule_catalog",
    "load_v4_vocabulary_field_mappings",
    "parse_v4_message",
    "run_v4_regression_suite",
    "validate_and_parse_v4_message",
    "validate_v4_message",
    "validate_v4_ich_rules",
    "validate_v4_message_vocabularies",
    "validate_v4_message_with_package",
    "validate_v4_submission_package",
]
