"""Independent eCTD v4.0 infrastructure.

This package deliberately does not import or reuse v3.2.2 validators.
Authority-specific regulatory rules remain separate from the harmonized
ICH message schema and controlled-vocabulary packages.
"""

from .controlled_vocabulary import (
    V4VocabularyRegistry,
    Vocabulary,
    VocabularyFinding,
    import_genericode,
)
from .schema import (
    V4SchemaPackage,
    inspect_schema_package,
    load_v4_schema,
    validate_v4_message,
    validate_v4_message_with_package,
)

__all__ = [
    "V4SchemaPackage",
    "V4VocabularyRegistry",
    "Vocabulary",
    "VocabularyFinding",
    "import_genericode",
    "inspect_schema_package",
    "load_v4_schema",
    "validate_v4_message",
    "validate_v4_message_with_package",
]
