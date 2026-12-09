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
        self.resize(820, 560)

        self.selected_folder: Path | None = None
        self.folder_label = QLabel("No submission folder selected")
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)

        choose_button = QPushButton("Choose submission folder")
        choose_button.clicked.connect(self.choose_folder)

        validate_button = QPushButton("Run available checks")
        validate_button.clicked.connect(self.run_validation)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Open eCTD Validator  |  Early development build"))
        layout.addWidget(self.folder_label)
        layout.addWidget(choose_button)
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

    def run_validation(self) -> None:
        if self.selected_folder is None:
            QMessageBox.information(self, "Select a folder", "Choose a submission folder first.")
            return

        try:
            findings = validate_submission(self.selected_folder)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Inspection failed", str(exc))
            return

        if not findings:
            self.results.setPlainText(
                "No findings from the currently implemented checks.\n"
                "This is not confirmation of full eCTD compliance."
            )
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
