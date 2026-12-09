"""Minimal desktop entry point for Open eCTD Validator."""

import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .validator import validate_submission


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Open eCTD Validator")
        self.resize(900, 620)

        self.selected_folder: Path | None = None
        self.selected_xsd: Path | None = None
        self.folder_label = QLabel("No submission folder selected")
        self.schema_label = QLabel("XSD: not selected (schema validation disabled)")
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)

        choose_button = QPushButton("Choose submission folder")
        choose_button.clicked.connect(self.choose_folder)

        schema_button = QPushButton("Choose local XSD (optional)")
        schema_button.clicked.connect(self.choose_schema)

        validate_button = QPushButton("Run available checks")
        validate_button.clicked.connect(self.run_validation)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Open eCTD Validator  |  Version 0.2.0 development build"))
        layout.addWidget(self.folder_label)
        layout.addWidget(choose_button)
        layout.addWidget(self.schema_label)
        layout.addWidget(schema_button)
        layout.addWidget(validate_button)
        layout.addWidget(self.results)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select eCTD submission folder")
        if folder:
            self.selected_folder = Path(folder)
            self.folder_label.setText(str(self.selected_folder))
            self.results.clear()

    def choose_schema(self) -> None:
        schema, _ = QFileDialog.getOpenFileName(
            self,
            "Select local XML Schema",
            "",
            "XML Schema (*.xsd);;All files (*)",
        )
        if schema:
            self.selected_xsd = Path(schema)
            self.schema_label.setText(f"XSD: {self.selected_xsd}")

    def run_validation(self) -> None:
        if self.selected_folder is None:
            QMessageBox.information(self, "Select a folder", "Choose a submission folder first.")
            return

        try:
            findings = validate_submission(self.selected_folder, self.selected_xsd)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Inspection failed", str(exc))
            return

        if not findings:
            message = "No findings from the currently implemented checks."
            if self.selected_xsd is None:
                message += "\nNo XSD was selected, so schema validation was not run."
            message += "\nThis is not confirmation of full eCTD compliance."
            self.results.setPlainText(message)
            return

        lines = [
            f"[{item.severity}] {item.rule_id} | {item.path or '(no path)'}\n"
            f"{item.message}\n"
            f"Recommendation: {item.recommendation or 'Review the finding.'}"
            for item in findings
        ]
        self.results.setPlainText("\n\n".join(lines))


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
