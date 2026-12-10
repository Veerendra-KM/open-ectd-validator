"""Desktop Regulatory Knowledge Explorer for the curated regulatory catalogue."""
from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QComboBox,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QPlainTextEdit, QSplitter, QHeaderView,
)

from .knowledge_base import load_knowledge_base, get_rule_relationship


class RegulatoryKnowledgeExplorer(QDialog):
    """Browse terminology, CTD hierarchy, lifecycle semantics and criteria."""

    def __init__(self, parent: QWidget | None = None, finding_record: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Regulatory Knowledge Explorer")
        self.resize(1120, 760)
        self.knowledge_base = load_knowledge_base()
        self._tab_records: dict[str, list[dict[str, Any]]] = {}
        self._tables: dict[str, QTableWidget] = {}
        self._details: dict[str, QPlainTextEdit] = {}

        root = QVBoxLayout(self)
        intro = QLabel(
            "Browse the curated regulatory catalogue. Entries are reference metadata, "
            "not a substitute for current authority specifications or executable validation."
        )
        intro.setWordWrap(True)
        root.addWidget(intro)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search terms, aliases, criteria, modules, operations or authority vocabulary…")
        self.search.textChanged.connect(self._apply_filter)
        root.addWidget(self.search)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._add_tab("FDA criteria", self._criteria(), ("ID", "Title", "Severity", "Effective", "Status"))
        self._add_tab("Terminology", self._terms(), ("ID", "Preferred term", "Scope", "Versions"))
        self._add_tab("CTD hierarchy", self._modules(), ("Module", "Title", "Classification", "Sections"))
        self._add_tab("Lifecycle", self._lifecycle(), ("Version", "Operation", "Target", "Content file"))
        self._add_tab("Authorities", self._authorities(), ("Authority", "Term", "Definition"))
        self._add_tab("Rule traceability", self._relationships(), ("Rule ID", "Criterion", "Modules", "Evidence"))
        if finding_record is not None:
            self._add_finding_context(finding_record)

        footer = QHBoxLayout()
        self.source_status = QLabel("Select an entry to inspect its definition, scope and sources.")
        self.source_status.setWordWrap(True)
        self.open_source = QPushButton("Open selected source")
        self.open_source.clicked.connect(self._open_source)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        footer.addWidget(self.source_status, 1)
        footer.addWidget(self.open_source)
        footer.addWidget(self.close_button)
        root.addLayout(footer)
        self._apply_filter("")

    def _add_finding_context(self, finding: dict[str, Any]) -> None:
        """Show the selected diagnostic beside its curated regulatory mapping."""
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel(
            f"Finding context: {finding.get('rule_id', 'Unknown rule')} | "
            f"{finding.get('severity', 'Unknown severity')}"
        )
        title.setWordWrap(True)
        layout.addWidget(title)
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        context = finding.get("regulatory_context") or {}
        relationship = get_rule_relationship(str(finding.get("rule_id", "")), self.knowledge_base)
        criterion_id = context.get("criterion_id")
        criterion = next((
            item for item in self.knowledge_base["criteria"]
            if criterion_id is not None and str(item.get("criterion_id")) == str(criterion_id)
            and (not context.get("authority") or item.get("authority", "").casefold()
                 in str(context.get("authority")).casefold())
        ), None)
        modules = []
        terms = []
        sources = []
        if relationship:
            module_ids = set(relationship.get("module_ids", []))
            term_ids = set(relationship.get("term_ids", []))
            modules = [item for item in self.knowledge_base["ctd_modules"]
                       if item.get("id") in module_ids]
            terms = [item for item in self.knowledge_base["terms"]
                     if item.get("id") in term_ids]
            source_ids = relationship.get("source_ids", [])
            sources = [{"id": source_id, **self.knowledge_base["sources"].get(source_id, {})}
                       for source_id in source_ids]
        if context.get("source_url"):
            sources.append({
                "id": "finding_regulatory_source",
                "title": context.get("source_title"),
                "version": context.get("source_version"),
                "url": context.get("source_url"),
            })
        payload = {
            "finding": finding,
            "regulatory_context": context,
            "criterion_record": criterion,
            "rule_relationship": relationship,
            "related_ctd_modules": modules,
            "related_terminology": terms,
            "source_specifications": sources,
            "interpretation": (
                "A criterion mapping is shown only when the rule has an explicit curated "
                "relationship or verified criterion record. Generic classifications are "
                "not authority-specific regulatory requirements."
            ),
        }
        detail.setPlainText(json.dumps(payload, indent=2, ensure_ascii=False))
        layout.addWidget(detail, 1)
        source_row = QHBoxLayout()
        self.finding_source_picker = QComboBox()
        for source in sources:
            if source.get("url"):
                label = f"{source.get('id')}: {source.get('title', source.get('url'))}"
                self.finding_source_picker.addItem(label, source["url"])
        open_button = QPushButton("Open linked specification")
        open_button.setEnabled(self.finding_source_picker.count() > 0)
        open_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self.finding_source_picker.currentData()))
            if self.finding_source_picker.currentData() else None
        )
        source_row.addWidget(self.finding_source_picker, 1)
        source_row.addWidget(open_button)
        layout.addLayout(source_row)
        self.tabs.addTab(page, "Selected finding")
        self.finding_context_detail = detail
        self.finding_context_payload = payload

    def _criteria(self) -> list[dict]:
        return self.knowledge_base["criteria"]

    def _terms(self) -> list[dict]:
        return self.knowledge_base["terms"]

    def _modules(self) -> list[dict]:
        return self.knowledge_base["ctd_modules"]

    def _lifecycle(self) -> list[dict]:
        return self.knowledge_base["lifecycle_operations"]

    def _authorities(self) -> list[dict]:
        rows = []
        for authority in self.knowledge_base["authority_terminology"]:
            for term in authority.get("terms", []):
                rows.append({
                    **term,
                    "authority": authority["authority"],
                    "jurisdiction": authority.get("jurisdiction", ""),
                })
        return rows

    def _relationships(self) -> list[dict]:
        return self.knowledge_base["rule_relationships"]

    def _add_tab(self, name: str, records: list[dict], columns: tuple[str, ...]) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        splitter = QSplitter(Qt.Vertical)
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(list(columns))
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setPlaceholderText("Select a row to see the full record and linked source specifications.")
        splitter.addWidget(table)
        splitter.addWidget(detail)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)
        self.tabs.addTab(page, name)
        self._tab_records[name] = records
        self._tables[name] = table
        self._details[name] = detail
        table.itemSelectionChanged.connect(lambda tab=name: self._show_selected(tab))
        self._populate(name, records)

    def _cells(self, tab: str, record: dict) -> list[str]:
        if tab == "FDA criteria":
            return [str(record.get(k, "")) for k in
                    ("id", "title", "severity", "effective_date", "implementation_status")]
        if tab == "Terminology":
            return [str(record.get("id", "")), str(record.get("preferred_term", "")),
                    str(record.get("scope", "")), ", ".join(record.get("versions", []))]
        if tab == "CTD hierarchy":
            return [str(record.get("number", "")), str(record.get("title", "")),
                    "Harmonised" if record.get("harmonised") else "Regional",
                    str(len(record.get("sections", [])))]
        if tab == "Lifecycle":
            return [str(record.get("version", "")), str(record.get("operation", "")),
                    str(record.get("target_required", "n/a")),
                    str(record.get("content_file_expected", "n/a"))]
        if tab == "Authorities":
            return [str(record.get("authority", "")), str(record.get("term", "")),
                    str(record.get("definition", ""))]
        return [str(record.get("rule_id", "")), str(record.get("criterion_id", "")),
                ", ".join(record.get("module_ids", [])), str(record.get("evidence", ""))]

    def _populate(self, tab: str, records: list[dict]) -> None:
        table = self._tables[tab]
        table.setRowCount(len(records))
        for row, record in enumerate(records):
            for col, value in enumerate(self._cells(tab, record)):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, row)
                table.setItem(row, col, item)
        if records:
            table.setCurrentCell(0, 0)
            table.selectRow(0)
            first = records[0]
            self._details[tab].setPlainText(json.dumps(first, indent=2, ensure_ascii=False))
            source_ids = first.get("source_ids", [])
            if hasattr(self, "source_status"):
                self.source_status.setText(
                    f"{tab}: {len(source_ids)} linked source(s). "
                    "Source metadata and URL are shown in the selected record."
                )
                self.open_source.setEnabled(bool(source_ids))
        else:
            self._details[tab].setPlainText("No catalogue entries match this search.")
            self.open_source.setEnabled(False)

    def _apply_filter(self, query: str) -> None:
        needle = query.casefold().strip()
        for tab, records in self._tab_records.items():
            filtered = []
            for record in records:
                haystack = json.dumps(record, ensure_ascii=False, sort_keys=True).casefold()
                if not needle or needle in haystack:
                    filtered.append(record)
            self._visible_records[tab] = filtered
            self._populate(tab, filtered)

    @property
    def _visible_records(self) -> dict[str, list[dict]]:
        if not hasattr(self, "__visible_records"):
            self.__visible_records = {}
        return self.__visible_records

    def _show_selected(self, tab: str) -> None:
        table = self._tables[tab]
        row = table.currentRow()
        records = self._visible_records.get(tab, [])
        if row < 0 or row >= len(records):
            return
        record = records[row]
        self._details[tab].setPlainText(json.dumps(record, indent=2, ensure_ascii=False))
        source_ids = record.get("source_ids", [])
        if tab == "Rule traceability":
            source_ids = record.get("source_ids", [])
        self.source_status.setText(
            f"{tab}: {len(source_ids)} linked source(s). "
            "Source metadata and URL are shown in the selected record."
        )
        self.open_source.setEnabled(bool(source_ids))

    def _open_source(self) -> None:
        tab = self.tabs.tabText(self.tabs.currentIndex())
        row = self._tables[tab].currentRow()
        records = self._visible_records.get(tab, [])
        if row < 0 or row >= len(records):
            return
        record = records[row]
        source_ids = record.get("source_ids", [])
        if not source_ids and tab == "Rule traceability":
            source_ids = record.get("source_ids", [])
        if not source_ids:
            QMessageBox.information(self, "No source linked", "This entry has no direct source link.")
            return
        source_id = source_ids[0]
        source = self.knowledge_base["sources"].get(source_id)
        if not source or not source.get("url"):
            QMessageBox.warning(self, "Source unavailable", "The catalogue source URL is missing.")
            return
        QDesktopServices.openUrl(QUrl(source["url"]))
