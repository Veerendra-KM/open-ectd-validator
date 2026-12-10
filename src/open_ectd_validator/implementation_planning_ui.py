"""Desktop review dialog for proposed regulatory implementation tasks."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from .change_impact import load_change_register, save_change_register
from .implementation_planning import (
    approve_task, assign_task, record_regression_check, set_plan_status,
    update_task_status,
)


class ImplementationPlanDialog(QDialog):
    def __init__(self, event_id: str, register_path: str | Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Regulatory Implementation Plan")
        self.resize(1050, 760)
        self.register_path = Path(register_path)
        self.event_id = event_id
        self.register = load_change_register(self.register_path)
        self.event = next(
            (item for item in self.register["events"] if item.get("event_id") == event_id),
            None,
        )
        if self.event is None or not isinstance(self.event.get("implementation_plan"), dict):
            raise ValueError("The selected change event has no implementation plan.")
        self.plan = self.event["implementation_plan"]

        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Tasks are proposals derived from comparison text and source-linked impact. "
            "Assign owners, record external regression evidence and obtain independent "
            "review. This workspace never activates or edits validation profiles."
        ))
        self.plan_status = QLabel()
        root.addWidget(self.plan_status)
        self.tasks = QTableWidget(0, 6)
        self.tasks.setHorizontalHeaderLabels([
            "Task", "Category", "Candidate rule", "Profiles", "Owner", "Status"
        ])
        self.tasks.setSelectionBehavior(QTableWidget.SelectRows)
        self.tasks.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tasks.itemSelectionChanged.connect(self._select_task)
        root.addWidget(self.tasks)

        form = QFormLayout()
        self.owner = QLineEdit()
        self.target_date = QLineEdit()
        self.target_date.setPlaceholderText("YYYY-MM-DD")
        self.task_note = QLineEdit()
        form.addRow("Task owner", self.owner)
        form.addRow("Target date", self.target_date)
        form.addRow("Task note", self.task_note)
        root.addLayout(form)

        assign_row = QHBoxLayout()
        assign = QPushButton("Assign / update task")
        assign.clicked.connect(self.assign_selected)
        start = QPushButton("Mark in progress")
        start.clicked.connect(self.start_selected)
        assign_row.addWidget(assign)
        assign_row.addWidget(start)
        root.addLayout(assign_row)

        regression = QFormLayout()
        self.suite = QLineEdit()
        self.outcome = QComboBox()
        self.outcome.addItems(["Pass", "Fail"])
        self.run_reference = QLineEdit()
        self.recorded_by = QLineEdit()
        self.test_note = QPlainTextEdit()
        self.test_note.setMaximumHeight(70)
        regression.addRow("Regression suite", self.suite)
        regression.addRow("Outcome", self.outcome)
        regression.addRow("Run / evidence reference", self.run_reference)
        regression.addRow("Recorded by", self.recorded_by)
        regression.addRow("Result note", self.test_note)
        root.addLayout(regression)
        test_button = QPushButton("Record regression result")
        test_button.clicked.connect(self.record_test)
        root.addWidget(test_button)

        approval = QFormLayout()
        self.reviewer = QLineEdit()
        self.approval_note = QLineEdit()
        approval.addRow("Independent reviewer", self.reviewer)
        approval.addRow("Approval note", self.approval_note)
        root.addLayout(approval)
        approval_row = QHBoxLayout()
        approve = QPushButton("Approve selected task")
        approve.clicked.connect(self.approve_selected)
        approve_plan = QPushButton("Approve complete implementation plan")
        approve_plan.clicked.connect(self.approve_complete_plan)
        approval_row.addWidget(approve)
        approval_row.addWidget(approve_plan)
        root.addLayout(approval_row)

        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMaximumHeight(120)
        root.addWidget(self.detail)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        root.addWidget(close)
        self._refresh()

    def _selected_task(self):
        rows = self.tasks.selectionModel().selectedRows()
        if not rows:
            return None
        row = rows[0].row()
        task_id = self.tasks.item(row, 0).data(256)
        return next((item for item in self.plan["tasks"]
                     if item["task_id"] == task_id), None)

    def _select_task(self):
        task = self._selected_task()
        if task is None:
            return
        self.owner.setText(task.get("owner", ""))
        self.target_date.setText(task.get("target_date") or "")
        self.detail.setPlainText(
            f"Task ID: {task['task_id']}\n"
            f"Title: {task['title']}\n"
            f"Candidate rule: {task.get('candidate_rule_id') or 'Not mapped'}\n"
            f"Candidate profiles: {', '.join(task.get('candidate_profiles', [])) or 'None linked'}\n"
            f"Source IDs: {', '.join(task.get('source_ids', [])) or 'None'}\n"
            f"Text evidence: {'; '.join(task.get('evidence', [])) or 'None'}\n"
            f"Regression records: {len(task.get('regression_checks', []))}\n"
            f"Approval: {task.get('approval') or 'Pending'}"
        )

    def _persist(self):
        save_change_register(self.register, self.register_path)
        self._refresh()

    def _refresh(self):
        self.plan_status.setText(
            f"Plan: {self.plan.get('status')} | "
            f"Tasks: {len(self.plan.get('tasks', []))} | "
            f"Approved: {sum(item.get('status') == 'Approved' for item in self.plan.get('tasks', []))} | "
            "Profile activation: disabled"
        )
        tasks = self.plan.get("tasks", [])
        self.tasks.setRowCount(len(tasks))
        for row, task in enumerate(tasks):
            values = [
                task.get("title", ""), task.get("category", ""),
                task.get("candidate_rule_id") or "Unmapped",
                ", ".join(task.get("candidate_profiles", [])) or "None",
                task.get("owner") or "Unassigned", task.get("status", ""),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 0:
                    cell.setData(256, task["task_id"])
                self.tasks.setItem(row, column, cell)
        self.tasks.resizeColumnsToContents()
        if tasks and not self.tasks.selectionModel().selectedRows():
            self.tasks.selectRow(0)
        elif not tasks:
            self.detail.setPlainText(
                "No implementation tasks were generated. The comparison may contain "
                "only unclassified changes, or no mapped candidate categories."
            )

    def _task_or_warn(self):
        task = self._selected_task()
        if task is None:
            QMessageBox.information(self, "Select a task", "Select a proposed task first.")
        return task

    def assign_selected(self):
        task = self._task_or_warn()
        if task is None:
            return
        try:
            assign_task(
                self.plan, task["task_id"], self.owner.text(),
                self.target_date.text().strip(), self.owner.text(),
                self.task_note.text(),
            )
            self._persist()
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Task not assigned", str(exc))

    def start_selected(self):
        task = self._task_or_warn()
        if task is None:
            return
        try:
            update_task_status(
                self.plan, task["task_id"], "In Progress",
                self.owner.text(), self.task_note.text(),
            )
            self._persist()
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Task not updated", str(exc))

    def record_test(self):
        task = self._task_or_warn()
        if task is None:
            return
        try:
            record_regression_check(
                self.plan, task["task_id"], suite=self.suite.text(),
                outcome=self.outcome.currentText(),
                run_reference=self.run_reference.text(),
                recorded_by=self.recorded_by.text(),
                note=self.test_note.toPlainText(),
            )
            self._persist()
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Regression result not recorded", str(exc))

    def approve_selected(self):
        task = self._task_or_warn()
        if task is None:
            return
        try:
            approve_task(
                self.plan, task["task_id"], self.reviewer.text(),
                self.approval_note.text(),
            )
            self._persist()
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Task approval blocked", str(exc))

    def approve_complete_plan(self):
        try:
            set_plan_status(
                self.plan, "Approved", self.reviewer.text(),
                self.approval_note.text(),
            )
            self._persist()
            QMessageBox.information(
                self, "Plan approved",
                "All proposed tasks have reviewer approval. No validation profile "
                "or executable rule has been activated or changed.",
            )
        except (ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Plan approval blocked", str(exc))
