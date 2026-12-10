"""Explicit controlled-vocabulary validation for eCTD v4.0 adapters."""

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True, slots=True)
class Vocabulary:
    vocabulary_id: str
    version: str
    codes: frozenset[str]


@dataclass(frozen=True, slots=True)
class VocabularyFinding:
    vocabulary_id: str
    code: str
    message: str


class V4VocabularyRegistry:
    """Registry of explicitly loaded code lists, never inferred from v3 lists."""

    def __init__(self, vocabularies: Iterable[Vocabulary] = ()) -> None:
        self._items: dict[str, Vocabulary] = {}
        for vocabulary in vocabularies:
            self.register(vocabulary)

    def register(self, vocabulary: Vocabulary) -> None:
        if not vocabulary.vocabulary_id.strip() or not vocabulary.version.strip():
            raise ValueError("Vocabulary ID and version are required.")
        if not vocabulary.codes:
            raise ValueError("A vocabulary must contain at least one code.")
        self._items[vocabulary.vocabulary_id] = vocabulary

    def validate(self, vocabulary_id: str, code: str) -> VocabularyFinding | None:
        vocabulary = self._items.get(vocabulary_id)
        if vocabulary is None:
            return VocabularyFinding(
                vocabulary_id, code, "Vocabulary is not loaded; validation was not performed."
            )
        if code not in vocabulary.codes:
            return VocabularyFinding(
                vocabulary_id, code,
                f"Code is not present in loaded vocabulary version {vocabulary.version}.",
            )
        return None

    def versions(self) -> Mapping[str, str]:
        return {key: item.version for key, item in self._items.items()}
