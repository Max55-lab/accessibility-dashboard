"""Accessible UI for previewing and approving adaptive profile changes."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


_DEFAULT_PROFILE = {
    "schema_version": 1,
    "profile_id": "my-access-setup",
    "name": "My accessibility setup",
    "preferences": {"ui_scale_percent": 125, "reduced_motion": True},
    "enabled_capabilities": [],
    "module_settings": {"reader": {"rate": 175}},
    "context_rules": [
        {
            "id": "browser-reading",
            "app_contains": "browser",
            "approved": False,
            "risk": "low",
            "module_settings": {"reader": {"rate": 165}},
        }
    ],
    "requires_confirmation": True,
}


class AdaptivePanel(QWidget):
    """Capability dashboard and user-approved adaptive configuration workflow."""

    def __init__(self, bus: Any, services: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.services = services
        self.engine = services.get("adaptive_engine")
        self.capabilities = services.get("capabilities")
        self._proposal_id = ""
        self._rollback_id = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(10)

        title = QLabel("Adaptive profiles & capabilities")
        title.setObjectName("panelTitle")
        root.addWidget(title)
        description = QLabel(
            "Preview a profile before applying it. NEXUS never starts the camera, "
            "microphone or another module just because a profile is selected. "
            "Unavailable and untested capabilities are shown explicitly."
        )
        description.setWordWrap(True)
        description.setObjectName("panelDescription")
        root.addWidget(description)

        self.capability_table = QTableWidget(0, 4)
        self.capability_table.setAccessibleName("Platform capability status")
        self.capability_table.setHorizontalHeaderLabels(["Capability", "State", "Permission", "Limitations"])
        self.capability_table.horizontalHeader().setStretchLastSection(True)
        self.capability_table.setMaximumHeight(190)
        self.capability_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.capability_table)
        refresh = QPushButton("Refresh capability status")
        refresh.clicked.connect(self.refresh_capabilities)
        root.addWidget(refresh, alignment=Qt.AlignmentFlag.AlignLeft)

        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItem("Guided recommendations", "guided")
        self.mode.addItem("Manual profile", "manual")
        self.mode.addItem("Application context", "context")
        self.mode.setAccessibleName("Adaptation mode")
        form.addRow("Adaptation mode", self.mode)
        self.app_name = QLineEdit()
        self.app_name.setPlaceholderText("e.g. Firefox or Chrome")
        self.app_name.setAccessibleName("Application context name")
        form.addRow("Active application (context mode)", self.app_name)
        root.addLayout(form)

        self.profile_json = QTextEdit()
        self.profile_json.setAccessibleName("Adaptive profile JSON")
        self.profile_json.setPlainText(json.dumps(_DEFAULT_PROFILE, indent=2, ensure_ascii=False))
        self.profile_json.setMinimumHeight(220)
        root.addWidget(QLabel("Profile configuration (Advanced JSON)"))
        root.addWidget(self.profile_json, 1)

        self.overrides_json = QTextEdit()
        self.overrides_json.setAccessibleName("Temporary manual overrides JSON")
        self.overrides_json.setPlaceholderText('{"reader": {"rate": 185}}')
        self.overrides_json.setMaximumHeight(70)
        root.addWidget(QLabel("Temporary manual overrides (optional)"))
        root.addWidget(self.overrides_json)

        actions = QHBoxLayout()
        evaluate = QPushButton("Preview changes")
        evaluate.clicked.connect(self.evaluate_profile)
        self.apply_button = QPushButton("Apply approved changes")
        self.apply_button.setObjectName("primary")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.apply_proposal)
        self.rollback_button = QPushButton("Rollback last change")
        self.rollback_button.setEnabled(False)
        self.rollback_button.clicked.connect(self.rollback_last)
        actions.addWidget(evaluate)
        actions.addWidget(self.apply_button)
        actions.addWidget(self.rollback_button)
        root.addLayout(actions)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setAccessibleName("Adaptive proposal details")
        self.output.setMaximumHeight(150)
        root.addWidget(self.output)
        self.status = QLabel("No profile evaluated yet.")
        self.status.setWordWrap(True)
        self.status.setObjectName("panelDescription")
        root.addWidget(self.status)

        self.refresh_capabilities()

    def refresh_capabilities(self) -> None:
        records = self.capabilities.list() if self.capabilities is not None else []
        self.capability_table.setRowCount(len(records))
        for row, record in enumerate(records):
            permission = "Not required"
            if record.get("requires_permission"):
                permission = "Granted" if record.get("permission_granted") is True else (
                    "Denied / required" if record.get("permission_granted") is False else "Unknown"
                )
            limitations = "; ".join(record.get("limitations", []))
            values = (record.get("capability_id", ""), record.get("state", "not_tested"), permission, limitations)
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                self.capability_table.setItem(row, column, item)

    def evaluate_profile(self) -> None:
        if self.engine is None:
            self.status.setText("Adaptive Engine service is unavailable.")
            return
        try:
            profile = json.loads(self.profile_json.toPlainText())
            overrides_text = self.overrides_json.toPlainText().strip()
            overrides = json.loads(overrides_text) if overrides_text else {}
            if not isinstance(overrides, dict):
                raise ValueError("Temporary overrides must be a JSON object.")
            proposal = self.engine.evaluate(
                profile,
                mode=str(self.mode.currentData()),
                app=self.app_name.text().strip(),
                manual_overrides=overrides,
            )
        except Exception as exc:
            self._proposal_id = ""
            self.apply_button.setEnabled(False)
            self.status.setText(f"Profile validation failed: {exc}")
            return
        self._proposal_id = proposal.proposal_id
        self.apply_button.setEnabled(bool(proposal.changes or proposal.preferences))
        self.output.setPlainText(json.dumps(proposal.to_dict(), indent=2, ensure_ascii=False))
        state = "Confirmation required" if proposal.requires_confirmation else "Pre-approved low-risk context rule"
        self.status.setText(
            f"{state}. {len(proposal.changes)} module(s) can be configured; "
            f"{len(proposal.preferences)} display preference(s) can be applied; "
            f"{len(proposal.blocked)} change(s) blocked by capability status. No modules have been started."
        )

    def apply_proposal(self) -> None:
        if not self._proposal_id or self.engine is None:
            return
        answer = QMessageBox.question(
            self,
            "Apply accessibility settings?",
            "Apply the previewed NEXUS settings? This does not start camera or microphone modules.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        result = self.engine.apply(self._proposal_id, approved=True)
        self._rollback_id = str(result.get("rollback_id") or "")
        self.rollback_button.setEnabled(bool(self._rollback_id))
        self.status.setText(f"Apply result: {result.get('status', 'unknown')}")
        self.output.setPlainText(json.dumps(result, indent=2, ensure_ascii=False))
        self.refresh_capabilities()

    def rollback_last(self) -> None:
        if not self._rollback_id or self.engine is None:
            return
        answer = QMessageBox.question(
            self,
            "Restore previous settings?",
            "Restore the settings captured before the last adaptive change?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        result = self.engine.rollback(self._rollback_id)
        self.status.setText(f"Rollback result: {result.get('status', 'unknown')}")
        self.output.setPlainText(json.dumps(result, indent=2, ensure_ascii=False))
        if result.get("status") == "rolled_back":
            self._rollback_id = ""
            self.rollback_button.setEnabled(False)
