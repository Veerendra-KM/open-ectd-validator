"""Minimal desktop entry point for Open eCTD Validator."""

import json
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QCheckBox,
    QFileDialog,
    QLabel,
    QLineEdit,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .report import build_report, write_csv_report, write_html_report, write_json_report
from .dashboard import build_dashboard_metrics, DEFAULT_SCORE_CONFIG
from .history import load_report_history, save_report_snapshot
from .knowledge_explorer import RegulatoryKnowledgeExplorer
from .change_management import RegulatoryChangeDialog
from .spec_comparator_ui import SpecificationComparatorDialog
from .rule_studio_ui import RuleChangeStudioDialog
from .portfolio import build_portfolio_metrics, write_portfolio_html
from .portfolio_registry import (add_snapshot, load_registry, materialize_projects, register_project, save_registry)
from .profiles import load_profile
from .resolution import (
    attach_resolutions, compare_reports, default_store_path,
    load_resolutions, save_resolutions, update_resolution,
)
from .validator import validate_submission
from .knowledge_base import get_rule_relationship
from .sequence_history import build_sequence_history, write_sequence_history_report
from .content_intelligence_ui import DocumentContentIntelligenceDialog
from .impact_review_ui import ImpactReviewWorkspaceDialog
from .impact_portfolio_ui import RegulatoryImpactPortfolioDialog
from .regulatory_traceability_ui import RegulatoryTraceabilityDialog
from .v4_workbench_ui import V4PackageWorkbenchDialog
from .v4_message_ui import V4MessageIntelligenceDialog
from .remediation import (
    add_remediation_evidence, approve_remediation_plan, create_remediation_plan,
    record_verification, update_remediation_plan,
)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Open eCTD Validator")
        self.resize(900, 660)

        self.selected_folder: Path | None = None
        self.selected_xsd: Path | None = None
        self.selected_eu_dtd: Path | None = None
        self.selected_v3_dtd: Path | None = None
        self.selected_stf_dtd: Path | None = None
        self.selected_xml_target: Path | None = None
        self.last_report: dict | None = None
        self.profile_selector = QComboBox()
        self.profile_selector.addItem("Generic checks only", None)
        profile_directory = Path(__file__).resolve().parents[2] / "profiles"
        if profile_directory.is_dir():
            for profile_file in sorted(profile_directory.glob("*.yaml")):
                try:
                    profile = load_profile(profile_file)
                except ValueError:
                    continue
                label = (
                    f"{profile.authority} | eCTD {profile.ectd_version} | "
                    f"M1 {profile.module_1_version}"
                )
                self.profile_selector.addItem(label, str(profile_file))
        self.folder_label = QLabel("No submission folder selected")
        self.schema_label = QLabel("XSD: not selected")
        self.eu_dtd_label = QLabel("EU regional DTD: not selected")
        self.v3_dtd_label = QLabel("ICH eCTD v3.2.2 DTD: not selected")
        self.stf_dtd_label = QLabel("ICH STF DTD v2.2: not selected")
        self.eu_m1_precheck = QCheckBox("Run EU eCTD v3.2.2 / M1 v3.1.1 pre-check")
        self.eu_m1_precheck.setToolTip("Checks eu-regional.xml in each detected sequence and validates it against a selected local EU regional DTD when provided. This is not full EU Validation Criteria v8.2 validation.")
        self.target_label = QLabel("XML target: not selected")
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        self.fda_criterion_2 = QCheckBox("Run FDA eCTD v3.2.2 criterion 2 pre-check (US DTD 3.3)")
        self.fda_criterion_2.setToolTip("Checks for us-regional.xml in each detected sequence. This is an independent presence pre-check, not full FDA validation.")

        choose_button = QPushButton("Choose submission folder")
        choose_button.clicked.connect(self.choose_folder)

        target_button = QPushButton("Choose XML document for XSD validation")
        target_button.clicked.connect(self.choose_xml_target)

        schema_button = QPushButton("Choose local XSD")
        schema_button.clicked.connect(self.choose_schema)

        eu_dtd_button = QPushButton("Choose local EU regional DTD")
        eu_dtd_button.clicked.connect(self.choose_eu_dtd)
        v3_dtd_button = QPushButton("Choose local ICH eCTD v3.2.2 DTD")
        v3_dtd_button.clicked.connect(self.choose_v3_dtd)
        stf_dtd_button = QPushButton("Choose local ICH STF DTD v2.2")
        stf_dtd_button.clicked.connect(self.choose_stf_dtd)

        validate_button = QPushButton("Run available checks")
        validate_button.clicked.connect(self.run_validation)

        export_html_button = QPushButton("Export HTML report")
        export_html_button.clicked.connect(lambda: self.export_report("html"))
        export_csv_button = QPushButton("Export CSV findings")
        export_csv_button.clicked.connect(lambda: self.export_report("csv"))
        export_json_button = QPushButton("Export JSON report")
        export_json_button.clicked.connect(lambda: self.export_report("json"))
        review_button = QPushButton("Manage reviewer decisions")
        review_button.clicked.connect(self.manage_resolutions)
        compare_button = QPushButton("Compare with previous JSON report")
        compare_button.clicked.connect(self.compare_with_previous)
        dashboard_button = QPushButton("Open visual analytics workspace")
        dashboard_button.clicked.connect(self.show_dashboard)
        portfolio_button = QPushButton("Open multi-submission portfolio dashboard")
        portfolio_button.clicked.connect(self.show_portfolio_dashboard)
        knowledge_button = QPushButton("Open regulatory knowledge explorer")
        knowledge_button.clicked.connect(self.show_knowledge_explorer)
        change_button = QPushButton("Open regulatory change impact intelligence")
        change_button.clicked.connect(self.show_regulatory_changes)
        spec_compare_button = QPushButton("Compare regulatory specification versions")
        spec_compare_button.clicked.connect(self.show_specification_comparator)
        rule_studio_button = QPushButton("Open regulatory rule change development studio")
        rule_studio_button.clicked.connect(self.show_rule_change_studio)
        sequence_history_button = QPushButton("Analyze ICH sequence history")
        sequence_history_button.clicked.connect(self.show_sequence_history)
        content_intelligence_button = QPushButton("Compare lifecycle-linked PDF content")
        content_intelligence_button.clicked.connect(self.show_document_content_intelligence)
        impact_review_button = QPushButton("Open regulatory impact review workspace")
        impact_review_button.clicked.connect(self.show_impact_review_workspace)
        impact_portfolio_button = QPushButton("Open regulatory impact portfolio dashboard")
        impact_portfolio_button.clicked.connect(self.show_impact_portfolio_dashboard)
        traceability_button = QPushButton("Open regulatory change-to-submission traceability")
        traceability_button.clicked.connect(self.show_regulatory_traceability)
        v4_workbench_button = QPushButton("Open eCTD v4.0 package workbench")
        v4_workbench_button.clicked.connect(self.show_v4_workbench)
        v4_message_button = QPushButton("Analyze eCTD v4.0 messages and Context of Use")
        v4_message_button.clicked.connect(self.show_v4_message_intelligence)
        self.finding_context_picker = QComboBox()
        self.finding_context_picker.setPlaceholderText("Select a finding to inspect its regulatory context")
        finding_context_button = QPushButton("Explain selected finding")
        finding_context_button.clicked.connect(self.show_finding_knowledge)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Open eCTD Validator  |  Version 0.4.0 development build"))
        layout.addWidget(QLabel("Regulatory validation profile"))
        layout.addWidget(self.profile_selector)
        layout.addWidget(self.folder_label)
        layout.addWidget(choose_button)
        layout.addWidget(self.target_label)
        layout.addWidget(target_button)
        layout.addWidget(self.schema_label)
        layout.addWidget(schema_button)
        layout.addWidget(self.fda_criterion_2)
        layout.addWidget(self.eu_dtd_label)
        layout.addWidget(eu_dtd_button)
        layout.addWidget(self.v3_dtd_label)
        layout.addWidget(v3_dtd_button)
        layout.addWidget(self.stf_dtd_label)
        layout.addWidget(stf_dtd_button)
        layout.addWidget(self.eu_m1_precheck)
        layout.addWidget(validate_button)
        layout.addWidget(export_html_button)
        layout.addWidget(export_csv_button)
        layout.addWidget(export_json_button)
        layout.addWidget(review_button)
        layout.addWidget(compare_button)
        layout.addWidget(dashboard_button)
        layout.addWidget(portfolio_button)
        layout.addWidget(knowledge_button)
        layout.addWidget(change_button)
        layout.addWidget(spec_compare_button)
        layout.addWidget(rule_studio_button)
        layout.addWidget(sequence_history_button)
        layout.addWidget(content_intelligence_button)
        layout.addWidget(impact_review_button)
        layout.addWidget(impact_portfolio_button)
        layout.addWidget(traceability_button)
        layout.addWidget(v4_workbench_button)
        layout.addWidget(v4_message_button)
        layout.addWidget(QLabel("Finding knowledge drill-down"))
        layout.addWidget(self.finding_context_picker)
        layout.addWidget(finding_context_button)
        layout.addWidget(self.results)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    def show_v4_workbench(self) -> None:
        dialog = V4PackageWorkbenchDialog(self)
        dialog.exec()

    def show_v4_message_intelligence(self) -> None:
        dialog = V4MessageIntelligenceDialog(self)
        dialog.exec()

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select eCTD submission folder")
        if folder:
            self.selected_folder = Path(folder)
            self.last_report = None
            self.folder_label.setText(str(self.selected_folder))
            self.results.clear()

    def choose_xml_target(self) -> None:
        xml_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select XML document to validate",
            str(self.selected_folder or Path.home()),
            "XML files (*.xml);;All files (*)",
        )
        if xml_file:
            self.selected_xml_target = Path(xml_file)
            self.target_label.setText(f"XML target: {self.selected_xml_target}")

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

    def choose_eu_dtd(self) -> None:
        dtd_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select EU regional DTD (eu-regional.dtd)",
            "",
            "DTD files (*.dtd);;All files (*)",
        )
        if dtd_file:
            self.selected_eu_dtd = Path(dtd_file)
            self.eu_dtd_label.setText(f"EU regional DTD: {self.selected_eu_dtd}")

    def choose_v3_dtd(self) -> None:
        dtd_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select ICH eCTD v3.2.2 DTD",
            "",
            "DTD files (*.dtd);;All files (*)",
        )
        if dtd_file:
            self.selected_v3_dtd = Path(dtd_file)
            self.v3_dtd_label.setText(f"ICH eCTD v3.2.2 DTD: {self.selected_v3_dtd}")

    def choose_stf_dtd(self) -> None:
        dtd_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select ICH Study Tagging File DTD v2.2",
            "",
            "DTD files (*.dtd);;All files (*)",
        )
        if dtd_file:
            self.selected_stf_dtd = Path(dtd_file)
            self.stf_dtd_label.setText(f"ICH STF DTD v2.2: {self.selected_stf_dtd}")

    def run_validation(self) -> None:
        if self.selected_folder is None:
            QMessageBox.information(self, "Select a folder", "Choose a submission folder first.")
            return

        execution_log: list[dict[str, str | int]] = []
        selected_profile = self.profile_selector.currentData()
        try:
            findings = validate_submission(
                self.selected_folder,
                self.selected_xsd,
                self.selected_xml_target,
                include_fda_criterion_2=(
                    self.fda_criterion_2.isChecked() if not selected_profile else False
                ),
                include_eu_m1_precheck=(
                    self.eu_m1_precheck.isChecked() if not selected_profile else False
                ),
                eu_dtd_path=self.selected_eu_dtd,
                v3_dtd_path=self.selected_v3_dtd,
                stf_dtd_path=self.selected_stf_dtd,
                profile_path=selected_profile,
                execution_log=execution_log,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Inspection failed", str(exc))
            return

        self.last_report = build_report(findings, self.selected_folder)
        if selected_profile:
            counts: dict[str, int] = {}
            for execution in execution_log:
                status = str(execution["status"])
                counts[status] = counts.get(status, 0) + 1
            self.last_report["profile_execution"] = {
                "profile_path": selected_profile,
                "summary": counts,
                "rules": execution_log,
            }
        try:
            store = load_resolutions(default_store_path(self.selected_folder))
            self.last_report["findings"] = attach_resolutions(self.last_report["findings"], store)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Reviewer sidecar unavailable", str(exc))
        try:
            save_report_snapshot(self.selected_folder, self.last_report)
        except OSError as exc:
            QMessageBox.warning(self, "History snapshot unavailable", str(exc))
        self.finding_context_picker.clear()
        for index, item in enumerate(self.last_report.get("findings", [])):
            label = (
                f"[{item.get('severity')}] {item.get('rule_id')} | "
                f"{item.get('path') or '(no path)'}"
            )
            self.finding_context_picker.addItem(label, index)
        summary = self.last_report["summary"]
        profile_header = ""
        if selected_profile:
            profile_header = (
                f"Profile rules: {len(execution_log)} | "
                f"Executed: {sum(item['status'] == 'executed' for item in execution_log)} | "
                f"Skipped: {sum(str(item['status']).startswith('skipped') for item in execution_log)} | "
                f"Failed: {sum(item['status'] == 'failed' for item in execution_log)}\\n"
            )
        header = (
            profile_header
            + f"Validation completed: {summary['total_findings']} finding(s) | "
            f"Errors: {summary['errors']} | Warnings: {summary['warnings']} | "
            f"Info: {summary['information']}\\n"
            "Only selected and implemented checks are represented. This is not "
            "confirmation of full eCTD compliance.\\n\\n"
        )
        if not findings:
            self.results.setPlainText(
                header + "No findings from the currently implemented checks."
            )
            return

        lines = [
            f"[{item.severity}] {item.rule_id} | {item.path or '(no path)'}"
            + (f" | line {item.line}, column {item.column}" if item.line else "")
            + f"\\n{item.message}\\n"
            + f"Recommendation: {item.recommendation or 'Review the finding.'}"
            for item in findings
        ]
        self.results.setPlainText(header + "\\n\\n".join(lines))


    def manage_resolutions(self) -> None:
        if self.last_report is None or self.selected_folder is None:
            QMessageBox.information(self, "No findings", "Run validation before managing reviewer decisions.")
            return
        findings = self.last_report.get("findings", [])
        if not findings:
            QMessageBox.information(self, "No findings", "There are no findings to review in this report.")
            return
        sidecar = default_store_path(self.selected_folder)
        try:
            store = load_resolutions(sidecar)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Cannot load reviewer decisions", str(exc))
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Finding review and resolution")
        dialog.resize(650, 430)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        finding_picker = QComboBox()
        for item in findings:
            label = f"[{item.get('severity')}] {item.get('rule_id')} | {item.get('path') or '(no path)'} | {item.get('finding_id')}"
            finding_picker.addItem(label, item.get("finding_id"))
        status_picker = QComboBox()
        status_picker.addItems(["Open", "In Review", "Resolved", "Accepted"])
        reviewer_input = QLineEdit()
        comment_input = QPlainTextEdit()
        comment_input.setPlaceholderText("Reviewer comments or investigation notes")
        note_input = QPlainTextEdit()
        note_input.setPlaceholderText("Resolution rationale or acceptance justification")
        remediation_button = QPushButton("Manage corrective-action plan")
        remediation_button.clicked.connect(lambda: manage_remediation())
        form.addRow("Finding", finding_picker)
        form.addRow("Status", status_picker)
        form.addRow("Reviewer", reviewer_input)
        form.addRow("Comment", comment_input)
        form.addRow("Resolution note", note_input)
        layout.addLayout(form)
        layout.addWidget(remediation_button)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        layout.addWidget(buttons)

        def load_selected(index: int) -> None:
            finding_id = finding_picker.itemData(index)
            current = store.get("resolutions", {}).get(finding_id, {})
            status_picker.setCurrentText(current.get("status", "Open"))
            reviewer_input.setText(current.get("reviewer", ""))
            comment_input.setPlainText(current.get("comment", ""))
            note_input.setPlainText(current.get("resolution_note", ""))

        def manage_remediation() -> None:
            nonlocal store
            finding_id = finding_picker.currentData()
            finding = next((item for item in findings if item.get("finding_id") == finding_id), None)
            if not finding:
                return
            relationship = get_rule_relationship(str(finding.get("rule_id", "")))
            plan_finding = dict(finding)
            plan_finding["rule_relationship"] = relationship or {}
            plan = store.get("remediation_plans", {}).get(finding_id)
            if plan is not None and plan.get("approval", {}).get("approved"):
                QMessageBox.information(dialog, "Plan approved", "This plan is approved and locked. Preserve it as the review record.")
                return
            if plan is None:
                seed = create_remediation_plan(
                    store, plan_finding,
                    verification_steps=["Re-run the relevant implemented validation check"],
                )
                store = seed
                plan = store["remediation_plans"][finding_id]

            plan_dialog = QDialog(dialog)
            plan_dialog.setWindowTitle("Corrective-action plan")
            plan_dialog.resize(720, 700)
            plan_layout = QVBoxLayout(plan_dialog)
            plan_form = QFormLayout()
            owner = QLineEdit(plan.get("owner", ""))
            plan_status = QComboBox()
            plan_status.addItems(["Draft", "Planned", "In Progress", "Implemented", "Rejected"])
            plan_is_verified = plan.get("status") == "Verified"
            plan_status.setCurrentText("Implemented" if plan_is_verified else plan.get("status", "Draft"))
            plan_status.setEnabled(not plan_is_verified)
            action = QPlainTextEdit()
            action.setPlainText(plan.get("action", ""))
            rationale = QPlainTextEdit()
            rationale.setPlainText(plan.get("rationale", ""))
            evidence_desc = QLineEdit()
            evidence_desc.setPlaceholderText("Evidence record description")
            evidence_type = QLineEdit()
            evidence_type.setPlaceholderText("e.g. Document review, updated XML, validation output")
            evidence_ref = QLineEdit()
            evidence_ref.setPlaceholderText("Controlled document ID or local evidence reference")
            checks = QComboBox()
            for step in plan.get("verification_steps", []):
                checks.addItem(step.get("description", ""), step.get("step_id"))
            check_status = QComboBox()
            check_status.addItems(["Pending", "Pass", "Fail"])
            verifier = QLineEdit()
            result_note = QPlainTextEdit()
            result_note.setPlaceholderText("Verification result and evidence reference")
            approver = QLineEdit()
            approval_note = QPlainTextEdit()
            approval_note.setPlaceholderText("Independent reviewer approval rationale")
            approve = QCheckBox("Approve plan after evidence and all verification checks pass")
            plan_form.addRow("Plan status", plan_status)
            plan_form.addRow("Action owner", owner)
            plan_form.addRow("Corrective action", action)
            plan_form.addRow("Rationale", rationale)
            plan_form.addRow("Evidence description", evidence_desc)
            plan_form.addRow("Evidence type", evidence_type)
            plan_form.addRow("Evidence reference", evidence_ref)
            plan_form.addRow("Verification step", checks)
            plan_form.addRow("Verification result", check_status)
            plan_form.addRow("Verified by", verifier)
            plan_form.addRow("Verification note", result_note)
            plan_form.addRow("Approving reviewer", approver)
            plan_form.addRow("Approval note", approval_note)
            plan_form.addRow("", approve)
            plan_layout.addLayout(plan_form)
            plan_layout.addWidget(QLabel(
                f"Evidence records currently attached: {len(plan.get('evidence', []))}. "
                "Evidence references are metadata only; source documents remain in your controlled repository."
            ))
            plan_buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
            plan_layout.addWidget(plan_buttons)

            def save_plan() -> None:
                nonlocal store
                try:
                    store = update_remediation_plan(
                        store, finding_id, status=None if plan_is_verified else plan_status.currentText(),
                        owner=owner.text(), action=action.toPlainText(),
                        rationale=rationale.toPlainText(),
                    )
                    if evidence_desc.text().strip() or evidence_type.text().strip():
                        store = add_remediation_evidence(
                            store, finding_id, description=evidence_desc.text(),
                            evidence_type=evidence_type.text(), reference=evidence_ref.text(),
                            added_by=reviewer_input.text(),
                        )
                    if checks.count() and check_status.currentText() != "Pending":
                        store = record_verification(
                            store, finding_id, checks.currentData(),
                            status=check_status.currentText(),
                            result_note=result_note.toPlainText(),
                            verified_by=verifier.text(),
                        )
                    if approve.isChecked():
                        store = approve_remediation_plan(
                            store, finding_id, reviewer=approver.text(),
                            note=approval_note.toPlainText(),
                        )
                    save_resolutions(store, sidecar)
                except (OSError, ValueError) as exc:
                    QMessageBox.warning(plan_dialog, "Plan not saved", str(exc))
                    return
                QMessageBox.information(
                    plan_dialog, "Corrective-action plan saved",
                    "The plan, evidence metadata, verification record and audit events were saved to the external reviewer sidecar. This is internal review evidence, not regulatory acceptance."
                )
                plan_dialog.accept()

            plan_buttons.accepted.connect(save_plan)
            plan_buttons.rejected.connect(plan_dialog.reject)
            plan_dialog.exec()

        def save_selected() -> None:
            nonlocal store
            finding_id = finding_picker.currentData()
            store = update_resolution(
                store,
                finding_id,
                status=status_picker.currentText(),
                reviewer=reviewer_input.text(),
                comment=comment_input.toPlainText(),
                resolution_note=note_input.toPlainText(),
            )
            try:
                save_resolutions(store, sidecar)
            except OSError as exc:
                QMessageBox.critical(dialog, "Save failed", str(exc))
                return
            if self.last_report is not None:
                self.last_report["findings"] = attach_resolutions(
                    self.last_report.get("findings", []), store
                )
            QMessageBox.information(dialog, "Saved", "Reviewer decision saved outside the submission folder.")
            dialog.accept()

        finding_picker.currentIndexChanged.connect(load_selected)
        buttons.accepted.connect(save_selected)
        buttons.rejected.connect(dialog.reject)
        load_selected(0)
        dialog.exec()

    def compare_with_previous(self) -> None:
        if self.last_report is None:
            QMessageBox.information(self, "No current report", "Run validation before comparing reports.")
            return
        source, _ = QFileDialog.getOpenFileName(
            self, "Select previous JSON validation report", "",
            "JSON reports (*.json);;All files (*)",
        )
        if not source:
            return
        try:
            previous = json.loads(Path(source).read_text(encoding="utf-8"))
            comparison = compare_reports(previous, self.last_report)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Comparison failed", str(exc))
            return
        destination, _ = QFileDialog.getSaveFileName(
            self, "Save before-and-after comparison", "ectd-quality-comparison.json",
            "JSON comparison (*.json)",
        )
        if not destination:
            return
        try:
            Path(destination).write_text(json.dumps(comparison, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(
            self, "Comparison exported",
            f"New: {len(comparison['new_findings'])} | Persistent: {len(comparison['persistent_findings'])} | Not reproduced: {len(comparison['resolved_or_not_reproduced'])}\\n\\n{destination}",
        )

    def show_dashboard(self) -> None:
        if self.last_report is None or self.selected_folder is None:
            QMessageBox.information(self, "No report available", "Run validation before opening the visual analytics workspace.")
            return
        history = load_report_history(self.selected_folder)
        if not history:
            history = [self.last_report]
        try:
            store = load_resolutions(default_store_path(self.selected_folder))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Reviewer data unavailable", str(exc))
            store = {"resolutions": {}}
        sequence_history = None
        try:
            sequence_history = build_sequence_history(
                self.selected_folder, ectd_version="3.2.2"
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self, "Document history unavailable",
                f"Validation analytics will open without the document-history tab.\\n{exc}",
            )
        from .visual_analytics import VisualAnalyticsDialog
        dialog = VisualAnalyticsDialog(
            history, store, self, sequence_history_result=sequence_history
        )
        dialog.exec()

    def show_portfolio_dashboard(self) -> None:
        registry_path = None
        try:
            registry = load_registry()
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Portfolio registry unavailable", str(exc))
            return

        sources, _ = QFileDialog.getOpenFileNames(
            self, "Import validation JSON snapshots", "",
            "JSON reports (*.json);;All files (*)",
        )
        if sources:
            existing_ids = [item["metadata"]["project_id"] for item in registry["projects"]]
            choices = ["Create a new project"] + existing_ids
            choice, accepted = QInputDialog.getItem(
                self, "Assign imported snapshots", "Add all selected reports to:",
                choices, 0, False,
            )
            if not accepted:
                return
            if choice == "Create a new project":
                project_id, accepted = QInputDialog.getText(
                    self, "Register portfolio project", "Unique project identifier:",
                )
                if not accepted or not project_id.strip():
                    return
                product, accepted = QInputDialog.getText(self, "Project metadata", "Product name:")
                if not accepted:
                    return
                application, accepted = QInputDialog.getText(self, "Project metadata", "Application / submission ID:")
                if not accepted:
                    return
                authority, accepted = QInputDialog.getText(self, "Project metadata", "Regulatory authority (e.g. FDA, EMA):")
                if not accepted:
                    return
            else:
                project_id = choice
                current = next(item for item in registry["projects"]
                               if item["metadata"]["project_id"] == project_id)
                metadata = current["metadata"]
                product, application, authority = (
                    metadata.get("product", ""), metadata.get("application", ""),
                    metadata.get("authority", ""),
                )

            register_project(
                registry, project_id=project_id, product=product,
                application=application, authority=authority,
            )
            imported, skipped = 0, 0
            for source in sources:
                try:
                    report = json.loads(Path(source).read_text(encoding="utf-8"))
                    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
                        skipped += 1
                        continue
                    root = Path(report.get("submission_root") or source).expanduser()
                    sidecar = default_store_path(root)
                    _, added = add_snapshot(
                        registry, project_id, source,
                        resolution_path=sidecar if sidecar.exists() else None,
                    )
                    imported += int(added)
                    skipped += int(not added)
                except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                    skipped += 1
                    QMessageBox.warning(self, "Snapshot skipped", f"{source}\\n{exc}")
            try:
                save_registry(registry)
            except OSError as exc:
                QMessageBox.critical(self, "Registry save failed", str(exc))
                return
            QMessageBox.information(
                self, "Portfolio registry updated",
                f"New snapshots added: {imported}\\nDuplicates or unreadable reports skipped: {skipped}",
            )

        projects = materialize_projects(registry)
        if not any(project["reports"] for project in projects):
            QMessageBox.information(
                self, "Portfolio is empty",
                "Import validation JSON reports to begin building project history.",
            )
            return
        metrics = build_portfolio_metrics(projects)
        from .visual_analytics import VisualAnalyticsDialog
        dialog = VisualAnalyticsDialog([], {"resolutions": {}}, self, portfolio_metrics=metrics)
        dialog.exec()

    def show_finding_knowledge(self) -> None:
        if self.last_report is None:
            QMessageBox.information(self, "No findings", "Run validation before inspecting finding context.")
            return
        index = self.finding_context_picker.currentData()
        findings = self.last_report.get("findings", [])
        if index is None or not findings:
            QMessageBox.information(self, "Select a finding", "Choose a finding from the list first.")
            return
        try:
            finding = findings[int(index)]
            dialog = RegulatoryKnowledgeExplorer(self, finding_record=finding)
            dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
            dialog.exec()
        except (IndexError, OSError, ValueError) as exc:
            QMessageBox.critical(self, "Finding context unavailable", str(exc))

    def show_specification_comparator(self) -> None:
        try:
            dialog = SpecificationComparatorDialog(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Specification comparator unavailable", str(exc))

    def show_rule_change_studio(self) -> None:
        try:
            dialog = RuleChangeStudioDialog(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Rule change studio unavailable", str(exc))

    def show_regulatory_changes(self) -> None:
        try:
            dialog = RegulatoryChangeDialog(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Regulatory change register unavailable", str(exc))

    def show_knowledge_explorer(self) -> None:
        try:
            dialog = RegulatoryKnowledgeExplorer(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Knowledge base unavailable", str(exc))



    def show_impact_review_workspace(self) -> None:
        try:
            dialog = ImpactReviewWorkspaceDialog(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Impact review workspace unavailable", str(exc))

    def show_impact_portfolio_dashboard(self) -> None:
        try:
            dialog = RegulatoryImpactPortfolioDialog(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Impact portfolio unavailable", str(exc))

    def show_regulatory_traceability(self) -> None:
        try:
            dialog = RegulatoryTraceabilityDialog(self)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Regulatory traceability unavailable", str(exc))

    def show_document_content_intelligence(self) -> None:
        if self.selected_folder is None:
            QMessageBox.information(
                self, "Select a submission",
                "Choose an eCTD submission folder before linking a PDF comparison to lifecycle history.",
            )
            return
        try:
            findings = self.last_report.get("findings", []) if self.last_report else []
            dialog = DocumentContentIntelligenceDialog(self.selected_folder, self, findings=findings)
            dialog.exec()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Document content intelligence unavailable", str(exc))

    def show_sequence_history(self) -> None:
        if self.selected_folder is None:
            QMessageBox.information(
                self, "Select a submission", "Choose an eCTD submission folder first."
            )
            return
        try:
            result = build_sequence_history(self.selected_folder, ectd_version="3.2.2")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Sequence history analysis failed", str(exc))
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("ICH eCTD v3.2.2 sequence history")
        dialog.resize(1050, 680)
        layout = QVBoxLayout(dialog)
        summary = result["summary"]
        layout.addWidget(QLabel(
            f"Sequences: {result['sequences_processed']} | "
            f"Lifecycle events: {summary['lifecycle_events']} | "
            f"Active documents: {summary['active_documents']} | "
            f"Review issues: {summary['issues']}"
        ))
        tabs = QTabWidget()

        def make_table(headers: list[str], rows: list[list[object]]) -> QTableWidget:
            table = QTableWidget(len(rows), len(headers))
            table.setHorizontalHeaderLabels(headers)
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            table.setAlternatingRowColors(True)
            for row_index, values in enumerate(rows):
                for column_index, value in enumerate(values):
                    table.setItem(
                        row_index, column_index,
                        QTableWidgetItem("" if value is None else str(value)),
                    )
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            table.horizontalHeader().setStretchLastSection(True)
            return table

        event_rows = [[
            item["sequence"], item["operation"], item.get("href"),
            item.get("modified_file"), item.get("resolved_target"),
            item["status"], item.get("document_id"),
        ] for item in result["events"]]
        tabs.addTab(make_table(
            ["Sequence", "Operation", "href", "modified-file",
             "Resolved target", "Status", "Document ID"], event_rows
        ), "Lifecycle events")

        active_rows = [[
            item["document_id"], item["href"], item.get("title"),
            item["introduced_in_sequence"], item["last_updated_in_sequence"],
            item["last_operation"], item["file_present"],
        ] for item in result["active_documents"]]
        tabs.addTab(make_table(
            ["Document ID", "Active href", "Title", "Introduced",
             "Last updated", "Last operation", "File present"], active_rows
        ), "Active documents")

        issue_rows = [[
            item.get("severity"), item["code"], item.get("sequence"),
            item.get("leaf_id"), item.get("modified_file") or item.get("href"),
            item["message"],
        ] for item in result["issues"]]
        tabs.addTab(make_table(
            ["Severity", "Issue", "Sequence", "Leaf ID", "Reference", "Details"],
            issue_rows,
        ), "Review issues")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        export_button = QPushButton("Export JSON history report")
        export_button.clicked.connect(lambda: export_history())
        buttons.addButton(export_button, QDialogButtonBox.ActionRole)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)

        def export_history() -> None:
            destination, _ = QFileDialog.getSaveFileName(
                dialog, "Export sequence history report",
                "ectd-sequence-history.json", "JSON report (*.json)",
            )
            if not destination:
                return
            try:
                write_sequence_history_report(result, destination)
            except OSError as exc:
                QMessageBox.critical(dialog, "Export failed", str(exc))
                return
            QMessageBox.information(
                dialog, "Report exported", f"Sequence history saved to:\\n{destination}"
            )
        dialog.exec()

    def export_report(self, report_format: str) -> None:
        if self.last_report is None:
            QMessageBox.information(
                self, "No report available",
                "Run the available checks before exporting a report.",
            )
            return

        filters = {
            "html": ("HTML report (*.html)", "html"),
            "csv": ("CSV findings (*.csv)", "csv"),
            "json": ("JSON report (*.json)", "json"),
        }
        description, extension = filters[report_format]
        destination, _ = QFileDialog.getSaveFileName(
            self, "Save validation report",
            f"ectd-validation-report.{extension}", description,
        )
        if not destination:
            return

        writers = {
            "html": write_html_report,
            "csv": write_csv_report,
            "json": write_json_report,
        }
        try:
            writers[report_format](self.last_report, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Report export failed", str(exc))
            return

        QMessageBox.information(
            self, "Report exported", f"Report saved to:\\n{destination}"
        )


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
