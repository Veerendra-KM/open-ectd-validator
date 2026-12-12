"""Desktop workbench for local ICH eCTD v4.0 schema and vocabulary packages."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget,
    QVBoxLayout, QWidget,
)

from .v4.controlled_vocabulary import V4VocabularyRegistry, import_genericode
from .v4.schema import inspect_schema_package, validate_v4_message_with_package


class V4PackageWorkbenchDialog(QDialog):
    """Validate v4 messages against selected local XSDs and load versioned CVs."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("eCTD v4.0 Package Workbench")
        self.resize(900, 650)
        self.package_root: Path | None = None
        self.vocabulary_registry = V4VocabularyRegistry()

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._schema_tab(), "Message schemas")
        self.tabs.addTab(self._vocabulary_tab(), "Controlled vocabularies")
        layout.addWidget(self.tabs)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        layout.addWidget(close_button)

    def _schema_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        form = QFormLayout()
        self.package_label = QLabel("ICH schema package: not selected")
        self.schema_package_version = QLineEdit()
        self.schema_package_version.setPlaceholderText("Enter the official ICH IG package version, e.g. 1.7")
        self.schema_picker = QComboBox()
        self.schema_picker.setMinimumWidth(500)
        self.message_label = QLabel("Message XML: not selected")
        choose_package = QPushButton("Choose extracted ICH v4.0 schema package")
        choose_package.clicked.connect(self._choose_package)
        choose_message = QPushButton("Choose v4.0 message XML")
        choose_message.clicked.connect(self._choose_message)
        self.schema_result = QPlainTextEdit()
        self.schema_result.setReadOnly(True)
        form.addRow("Package", self.package_label)
        form.addRow("Official package version", self.schema_package_version)
        form.addRow("Package folder", choose_package)
        form.addRow("Entry-point XSD", self.schema_picker)
        form.addRow("Message", self.message_label)
        form.addRow("Message file", choose_message)
        layout.addLayout(form)
        validate = QPushButton("Validate message against selected package schema")
        validate.clicked.connect(self._validate_message)
        layout.addWidget(validate)
        layout.addWidget(QLabel(
            "Select the extracted ICH package, preserving both coreschemas/ and schema/. "
            "Choose the message schema appropriate to the XML message. This validates "
            "the selected harmonized schema only, not regional Module 1 requirements."
        ))
        layout.addWidget(self.schema_result)
        return widget

    def _vocabulary_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        form = QFormLayout()
        self.cv_file = QLabel("Genericode file: not selected")
        self.cv_id = QLineEdit()
        self.cv_version = QLineEdit()
        self.cv_code_column = QLineEdit()
        self.cv_label_column = QLineEdit()
        self.cv_id.setPlaceholderText("Exact vocabulary identifier from official package")
        self.cv_version.setPlaceholderText("e.g. 7.0")
        self.cv_code_column.setPlaceholderText("Exact Genericode ColumnRef for code")
        self.cv_label_column.setPlaceholderText("Optional label column identifier")
        choose_cv = QPushButton("Choose local Genericode XML")
        choose_cv.clicked.connect(self._choose_cv)
        form.addRow("Genericode source", self.cv_file)
        form.addRow("Source file", choose_cv)
        form.addRow("Vocabulary ID", self.cv_id)
        form.addRow("Vocabulary version", self.cv_version)
        form.addRow("Code column ID", self.cv_code_column)
        form.addRow("Label column ID", self.cv_label_column)
        layout.addLayout(form)
        actions = QHBoxLayout()
        import_button = QPushButton("Import vocabulary into this session")
        import_button.clicked.connect(self._import_cv)
        actions.addWidget(import_button)
        layout.addLayout(actions)
        self.cv_selector = QComboBox()
        self.cv_code = QLineEdit()
        self.cv_code.setPlaceholderText("Enter code to validate")
        self.cv_result = QPlainTextEdit()
        self.cv_result.setReadOnly(True)
        validate_button = QPushButton("Validate code against selected version")
        validate_button.clicked.connect(self._validate_cv_code)
        layout.addWidget(QLabel("Loaded vocabulary/version"))
        layout.addWidget(self.cv_selector)
        layout.addWidget(self.cv_code)
        layout.addWidget(validate_button)
        layout.addWidget(self.cv_result)
        return widget

    def _choose_package(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select extracted ICH eCTD v4.0 schema package")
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
        for path in package.xsd_files:
            self.schema_picker.addItem(str(path.relative_to(package.root)), str(path))
        self.schema_result.setPlainText(
            f"Package inspected successfully.\n"
            f"XSD files discovered: {len(package.xsd_files)}\n"
            f"Schema inventory SHA-256: {package.package_sha256}\n"
            "Record the exact official package version. No schema has been "
            "assumed as the message entry point; select the schema appropriate "
            "to the message type."
        )

    def _choose_message(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select eCTD v4.0 message XML", "", "XML files (*.xml);;All files (*)"
        )
        if filename:
            self.message_path = Path(filename)
            self.message_label.setText(str(self.message_path))

    def _validate_message(self) -> None:
        if self.package_root is None or not self.schema_picker.currentData():
            QMessageBox.information(self, "Schema package required", "Select a complete ICH schema package and an entry-point XSD.")
            return
        package_version = self.schema_package_version.text().strip()
        if not package_version:
            QMessageBox.information(self, "Package version required", "Enter the version printed in the official ICH Implementation Guide Package documentation.")
            return
        message = getattr(self, "message_path", None)
        if message is None:
            QMessageBox.information(self, "Message required", "Select a v4.0 message XML file.")
            return
        diagnostics = validate_v4_message_with_package(
            message, self.schema_picker.currentData(), self.package_root
        )
        if diagnostics:
            self.schema_result.setPlainText(
                f"Declared ICH package version: {package_version}\n"
                "Schema validation reported diagnostics:\n\n"
                + "\n".join(diagnostics)
            )
        else:
            self.schema_result.setPlainText(
                f"The selected XML message is valid against the selected local XSD "
                f"from declared ICH package version {package_version}. "
                "This result does not establish regional Module 1 or complete submission conformance."
            )

    def _choose_cv(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select local ICH Genericode vocabulary", "",
            "Genericode XML (*.xml *.gc);;All files (*)",
        )
        if filename:
            self.cv_path = Path(filename)
            self.cv_file.setText(str(self.cv_path))

    def _import_cv(self) -> None:
        source = getattr(self, "cv_path", None)
        if source is None:
            QMessageBox.information(self, "Genericode required", "Select a local Genericode file.")
            return
        try:
            vocabulary = import_genericode(
                source,
                vocabulary_id=self.cv_id.text().strip(),
                version=self.cv_version.text().strip(),
                code_column_id=self.cv_code_column.text().strip(),
                label_column_id=self.cv_label_column.text().strip() or None,
            )
            self.vocabulary_registry.register(vocabulary)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Vocabulary import failed", str(exc))
            return
        label = f"{vocabulary.vocabulary_id} | {vocabulary.version}"
        self.cv_selector.addItem(label, (vocabulary.vocabulary_id, vocabulary.version))
        self.cv_result.setPlainText(
            f"Imported {len(vocabulary.codes)} codes.\n"
            f"Source SHA-256: {vocabulary.source_sha256}\n"
            "Vocabulary remains in this workbench session; no package or source file was modified."
        )

    def _validate_cv_code(self) -> None:
        key = self.cv_selector.currentData()
        if not key:
            QMessageBox.information(self, "Vocabulary required", "Import a vocabulary first.")
            return
        vocabulary_id, version = key
        code = self.cv_code.text().strip()
        finding = self.vocabulary_registry.validate(vocabulary_id, code, version=version)
        if finding:
            self.cv_result.setPlainText(f"NOT FOUND / NOT VALID: {finding.message}")
        else:
            vocabulary = self.vocabulary_registry.get(vocabulary_id, version)
            label = vocabulary.labels.get(code, "") if vocabulary else ""
            self.cv_result.setPlainText(
                f"Code is present in {vocabulary_id} version {version}."
                + (f"\nLabel: {label}" if label else "")
            )
