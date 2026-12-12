"""Desktop workspace for parsing and analysing ICH eCTD v4.0 messages."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from .v4.controlled_vocabulary import V4VocabularyRegistry, import_genericode
from .v4.ich_cv_package import load_ich_cv_package
from .v4.lifecycle import (
    analyze_v4_lifecycle,
    analyze_v4_relationships,
    validate_v4_history_rules,
)
from .v4.message_parser import parse_v4_message, validate_and_parse_v4_message
from .v4.schema import inspect_schema_package
from .v4.vocabulary_mapping import (
    load_v4_vocabulary_field_mappings,
    validate_v4_message_vocabularies,
)


class V4MessageIntelligenceDialog(QDialog):
    """Schema-gated message parsing, relationship analysis and lifecycle review."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("eCTD v4.0 Message Intelligence")
        self.resize(980, 760)
        self.package_root: Path | None = None
        self.message_paths: list[Path] = []
        self.cv_path: Path | None = None
        self.cv_package_path: Path | None = None
        self.mapping_path = (
            Path(__file__).resolve().parents[2]
            / "profiles" / "ectd_v4_0_vocabulary_field_mappings.yaml"
        )
        self.vocabulary_registry = V4VocabularyRegistry()

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.package_label = QLabel("ICH schema package: not selected")
        self.schema_picker = QComboBox()
        self.version_input = QLineEdit("1.7")
        self.message_label = QLabel("No message XML files selected")
        self.mapping_label = QLabel(str(self.mapping_path) if self.mapping_path.is_file() else "Mapping YAML: not selected")
        self.cv_label = QLabel("Genericode file: not selected")
        self.cv_package_label = QLabel("ICH CV package ZIP: not selected")
        self.cv_id = QLineEdit("ich-context-of-use")
        self.cv_version = QLineEdit("6")
        self.cv_code_column = QLineEdit("code")
        self.cv_label_column = QLineEdit("description")
        self.cv_code_column.setPlaceholderText("Exact code ColumnRef from Genericode")
        self.cv_label_column.setPlaceholderText("Optional label ColumnRef")
        form.addRow("Official ICH package version", self.version_input)
        form.addRow("Schema package", self.package_label)
        form.addRow("Entry-point XSD", self.schema_picker)
        form.addRow("Message XML files", self.message_label)
        form.addRow("Vocabulary field mapping", self.mapping_label)
        form.addRow("ICH CV package ZIP (recommended)", self.cv_package_label)
        form.addRow("Genericode source (manual import)", self.cv_label)
        form.addRow("Vocabulary ID / version", self._pair(self.cv_id, self.cv_version))
        form.addRow("Code ColumnRef", self.cv_code_column)
        form.addRow("Label ColumnRef", self.cv_label_column)
        layout.addLayout(form)

        actions = QHBoxLayout()
        choose_package = QPushButton("Choose schema package")
        choose_package.clicked.connect(self._choose_package)
        choose_messages = QPushButton("Choose message XML files")
        choose_messages.clicked.connect(self._choose_messages)
        choose_mapping = QPushButton("Choose field mapping YAML")
        choose_mapping.clicked.connect(self._choose_mapping)
        choose_cv_package = QPushButton("Choose ICH CV package ZIP")
        choose_cv_package.clicked.connect(self._choose_cv_package)
        choose_cv = QPushButton("Choose single Genericode")
        choose_cv.clicked.connect(self._choose_cv)
        import_cv = QPushButton("Import single vocabulary")
        import_cv.clicked.connect(self._import_cv)
        for button in (choose_package, choose_messages, choose_mapping, choose_cv_package, choose_cv, import_cv):
            actions.addWidget(button)
        layout.addLayout(actions)

        run_button = QPushButton("Validate, parse and analyse selected messages")
        run_button.clicked.connect(self._run_analysis)
        layout.addWidget(run_button)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        layout.addWidget(close_button)

    @staticmethod
    def _pair(left: QLineEdit, right: QLineEdit):
        from PySide6.QtWidgets import QWidget, QHBoxLayout
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(left)
        row.addWidget(right)
        return widget

    def _choose_package(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select extracted ICH v4.0 schema package")
        if not folder:
            return
        try:
            package = inspect_schema_package(folder)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Invalid schema package", str(exc))
            return
        self.package_root = package.root
        self.package_label.setText(str(package.root))
        self.schema_picker.clear()
        for schema in package.xsd_files:
            self.schema_picker.addItem(str(schema.relative_to(package.root)), str(schema))
        self.output.setPlainText(
            f"Package inspected. XSD files: {len(package.xsd_files)}\n"
            f"Inventory SHA-256: {package.package_sha256}\n"
            "Choose the exact message entry-point XSD from the official package."
        )

    def _choose_messages(self) -> None:
        filenames, _ = QFileDialog.getOpenFileNames(
            self, "Select v4.0 submissionunit.xml message(s)", "",
            "XML files (*.xml);;All files (*)",
        )
        if filenames:
            self.message_paths = [Path(value) for value in filenames]
            self.message_label.setText(f"{len(self.message_paths)} XML file(s) selected")

    def _choose_mapping(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select vocabulary field mapping YAML", "",
            "YAML files (*.yaml *.yml);;All files (*)",
        )
        if filename:
            self.mapping_path = Path(filename)
            self.mapping_label.setText(str(self.mapping_path))

    def _choose_cv_package(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select official ICH CV Package v1.0.3", "",
            "ZIP archives (*.zip);;All files (*)",
        )
        if not filename:
            return
        try:
            package = load_ich_cv_package(filename)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "ICH CV package import failed", str(exc))
            return
        self.cv_package_path = Path(filename)
        self.cv_package_label.setText(
            f"ICH CV v{package.package_version} / workbook v{package.workbook_version}; "
            f"{len(package.vocabularies)} code lists; SHA-256 {package.package_sha256[:16]}…"
        )
        self.output.setPlainText(json.dumps(package.manifest(), indent=2))

    def _choose_cv(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select local ICH Genericode CodeList", "",
            "Genericode XML (*.xml *.gc);;All files (*)",
        )
        if filename:
            self.cv_path = Path(filename)
            self.cv_label.setText(str(self.cv_path))

    def _import_cv(self) -> None:
        if self.cv_path is None:
            QMessageBox.information(self, "Genericode required", "Select a local Genericode file.")
            return
        try:
            vocabulary = import_genericode(
                self.cv_path,
                vocabulary_id=self.cv_id.text().strip(),
                version=self.cv_version.text().strip(),
                code_column_id=self.cv_code_column.text().strip(),
                label_column_id=self.cv_label_column.text().strip() or None,
            )
            self.vocabulary_registry.register(vocabulary)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Vocabulary import failed", str(exc))
            return
        self.output.setPlainText(
            f"Imported {len(vocabulary.codes)} codes into {vocabulary.vocabulary_id} "
            f"version {vocabulary.version}.\nSource SHA-256: {vocabulary.source_sha256}"
        )

    def _run_analysis(self) -> None:
        if self.package_root is None or not self.schema_picker.currentData():
            QMessageBox.information(self, "Schema package required", "Select the official package and message entry-point XSD.")
            return
        version = self.version_input.text().strip()
        if not version:
            QMessageBox.information(self, "Version required", "Enter the declared ICH Implementation Guide version.")
            return
        if not self.message_paths:
            QMessageBox.information(self, "Messages required", "Select one or more submissionunit.xml files.")
            return
        try:
            # Parse first to order messages by their declared sequence number,
            # then require schema validation before analysis.
            preliminary = []
            rejected: list[dict[str, str]] = []
            for path in self.message_paths:
                try:
                    preliminary.append((
                        path,
                        parse_v4_message(path, implementation_guide_version=version),
                    ))
                except (OSError, ValueError) as exc:
                    rejected.append({"file": path.name, "reason": str(exc)})
            preliminary.sort(key=lambda item: (
                item[1].submission_unit.sequence_number
                if item[1].submission_unit.sequence_number is not None else 10**9,
                str(item[0]),
            ))
            messages = []
            for path, parsed in preliminary:
                try:
                    validated = validate_and_parse_v4_message(
                        path, self.schema_picker.currentData(), self.package_root,
                        implementation_guide_version=version,
                        required_implementation_guide_version=version,
                    )
                    messages.append(validated)
                except (OSError, ValueError) as exc:
                    rejected.append({"file": path.name, "reason": str(exc)})

            relationship_result = analyze_v4_relationships(messages)
            lifecycle_result = analyze_v4_lifecycle(messages)
            appendix_history_findings = validate_v4_history_rules(messages)
            rule_engine_results = []
            for message in messages:
                if message.source_xml is None:
                    continue
                engine_result = validate_v4_ich_rules(
                    message.source_xml,
                    target_implementation_guide_version=version,
                    submission_root=(
                        message.source_xml.parent.parent
                        if message.submission_unit.sequence_number is not None
                        and message.source_xml.parent.name == str(message.submission_unit.sequence_number)
                        else message.source_xml.parent
                    ),
                    schema_file=self.schema_picker.currentData(),
                    schema_package_root=self.package_root,
                    cv_package_file=self.cv_package_path,
                )
                rule_engine_results.append({
                    "message_id": message.message_id,
                    "rule_pack_id": engine_result.rule_pack_id,
                    "source_guide_version": engine_result.source_guide_version,
                    "target_guide_version": engine_result.target_guide_version,
                    "release_verification": engine_result.release_verification,
                    "schema_validated_separately": engine_result.schema_validated_separately,
                    "coverage_status": engine_result.coverage_status,
                    "passed_selected_checks": engine_result.passed,
                    "executed_rule_ids": list(engine_result.executed_rule_ids),
                    "skipped_rule_ids": list(engine_result.skipped_rule_ids),
                    "partial_rule_ids": list(engine_result.partial_rule_ids),
                    "cv_package_version": engine_result.cv_package_version,
                    "cv_package_sha256": engine_result.cv_package_sha256,
                    "findings": [{
                        "rule_id": finding.rule_id,
                        "severity": finding.severity,
                        "category": finding.category,
                        "message": finding.message,
                        "path": finding.path,
                        "source_guide_version": finding.source_guide_version,
                        "applicability": finding.applicability,
                    } for finding in engine_result.findings],
                })

            mappings = ()
            vocabulary_results = []
            if self.mapping_path.is_file():
                mappings = load_v4_vocabulary_field_mappings(self.mapping_path)
                if self.vocabulary_registry.entries():
                    for message in messages:
                        if message.source_xml:
                            findings = validate_v4_message_vocabularies(
                                message.source_xml, self.vocabulary_registry, mappings
                            )
                            vocabulary_results.extend({
                                "message": message.message_id,
                                "mapping_id": finding.mapping_id,
                                "field": finding.field_name,
                                "code": finding.code,
                                "code_system": finding.code_system,
                                "vocabulary": finding.vocabulary_id,
                                "version": finding.version,
                                "message_text": finding.message,
                            } for finding in findings)

            report = {
                "implementation_guide_version": version,
                "validated_message_count": len(messages),
                "rejected_messages": rejected,
                "messages": [{
                    "message_id": message.message_id,
                    "application_id": message.application_id,
                    "submission_unit_id": message.submission_unit.submission_unit_id,
                    "sequence_number": message.submission_unit.sequence_number,
                    "submission_unit_type": message.submission_unit.submission_unit_type,
                    "submission_unit_type_code_system": message.submission_unit.submission_unit_type_code_system,
                    "contexts_of_use": [{
                        "id": context.context_of_use_id,
                        "status": context.status_code,
                        "code": context.code,
                        "code_system": context.code_system,
                        "document_reference_id": context.document_reference_id,
                        "related_context_ids": list(context.related_context_of_use_ids),
                        "priority_number": context.priority_number,
                    } for context in message.submission_unit.context_of_use],
                    "documents": [{
                        "id": document.document_id,
                        "title": document.title,
                        "file_reference": str(document.file_path) if document.file_path else None,
                        "media_type": document.media_type,
                        "language": document.language,
                        "checksum_algorithm": document.checksum_algorithm,
                        "checksum": document.checksum,
                    } for document in message.submission_unit.document_references],
                } for message in messages],
                "ich_appendix2_rule_engine": rule_engine_results,
                "relationship_findings": [{
                    "rule_id": finding.rule_id,
                    "severity": finding.severity,
                    "message": finding.message,
                    "context_of_use_id": finding.context_of_use_id,
                    "document_id": finding.document_id,
                } for finding in relationship_result.findings],
                "lifecycle_events": [{
                    "message_id": event.message_id,
                    "sequence_number": event.sequence_number,
                    "context_of_use_id": event.context_of_use_id,
                    "event": event.event,
                    "related_context_ids": list(event.related_context_ids),
                    "document_id": event.document_id,
                } for event in lifecycle_result.events],
                "appendix2_history_findings": [{
                    "rule_id": finding.rule_id,
                    "severity": finding.severity,
                    "message": finding.message,
                    "context_of_use_id": finding.context_of_use_id,
                    "document_id": finding.document_id,
                } for finding in appendix_history_findings],
                "lifecycle_findings": [{
                    "rule_id": finding.rule_id,
                    "severity": finding.severity,
                    "message": finding.message,
                    "context_of_use_id": finding.context_of_use_id,
                } for finding in lifecycle_result.findings],
                "final_context_status": dict(lifecycle_result.final_context_status),
                "document_reuse": dict(lifecycle_result.document_reuse),
                "vocabulary_findings": vocabulary_results,
                "vocabulary_validation": (
                    "executed against configured exact releases"
                    if self.vocabulary_registry.entries() and mappings
                    else "not run: import the mapped Genericode release"
                ),
                "limitations": [
                    "Only messages passing the selected local XSD are included in semantic analysis.",
                    "The operator-declared IG release is not cryptographically authenticated by the schema inventory hash.",
                    "Regional Module 1 and authority-specific validation rules are not included.",
                    "External v3.2.2 forward-compatibility references require the originating dossier history for full verification.",
                    "Document file references are reported as supplied; this workspace does not resolve or modify submission files.",
                ],
            }
            self.output.setPlainText(json.dumps(report, indent=2, ensure_ascii=False))
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "v4.0 analysis failed", str(exc))
