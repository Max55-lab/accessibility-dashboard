"""Extended pages: recordings, privacy, context help/demo and gaze keyboard.

These are plain Qt views over the local-only services registered in ``main.py``.
They never import an adapter directly, so the pages keep working when all
modules are stopped -- useful for reviewing an evaluation after a session.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


def _service(services: Dict[str, Any], name: str) -> Any:
    return services.get(name)


class TasksPanel(QWidget):
    """Record, replay and inspect tasks; export the evaluation report."""

    def __init__(self, bus: Any, services: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.services = services
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Tasks & evaluation")
        title.setObjectName("panelTitle")
        root.addWidget(title)

        row = QHBoxLayout()
        self.name_input = QLineEdit("task")
        self.name_input.setPlaceholderText("Task name")
        row.addWidget(self.name_input)
        start = QPushButton("Start recording")
        start.clicked.connect(self._start)
        row.addWidget(start)
        stop = QPushButton("Save recording")
        stop.clicked.connect(self._stop)
        row.addWidget(stop)
        replay = QPushButton("Replay")
        replay.clicked.connect(self._replay)
        row.addWidget(replay)
        delete = QPushButton("Delete")
        delete.clicked.connect(self._delete)
        row.addWidget(delete)
        root.addLayout(row)

        self.state_label = QLabel("Not recording")
        root.addWidget(self.state_label)
        self.list_widget = QListWidget()
        self.list_widget.setAccessibleName("Recorded tasks")
        root.addWidget(self.list_widget, 1)
        self.timeline = QPlainTextEdit()
        self.timeline.setAccessibleName("Task timeline")
        self.timeline.setReadOnly(True)
        self.timeline.setPlaceholderText("Timeline of the selected recording")
        root.addWidget(self.timeline)
        self.list_widget.currentTextChanged.connect(self._show_timeline)

        export_row = QHBoxLayout()
        csv_button = QPushButton("Export CSV report")
        csv_button.clicked.connect(self._export_csv)
        export_row.addWidget(csv_button)
        json_button = QPushButton("Export JSON report")
        json_button.clicked.connect(self._export_json)
        export_row.addWidget(json_button)
        root.addLayout(export_row)
        self.refresh()

    def refresh(self) -> None:
        recorder = _service(self.services, "task_recorder")
        names = recorder.names() if recorder is not None else []
        self.list_widget.clear()
        self.list_widget.addItems(names)

    def _show_timeline(self, name: str) -> None:
        recorder = _service(self.services, "task_recorder")
        if recorder is None or not name:
            return
        lines = [
            f"{step.get('at_seconds', 0):>6.2f}s  {step.get('kind', '')}  {step.get('description', '')}"
            for step in recorder.timeline(name)
        ]
        self.timeline.setPlainText("\n".join(lines) or "No steps recorded.")

    def _start(self) -> None:
        self.bus.publish("task.record", {"command": "start", "name": self.name_input.text()})
        self.state_label.setText("Recording…")

    def _stop(self) -> None:
        self.bus.publish("task.record", {"command": "stop"})
        self.state_label.setText("Saved")
        self.refresh()

    def _replay(self) -> None:
        item = self.list_widget.currentItem()
        if item is not None:
            self.bus.publish("task.replay", {"name": item.text()})

    def _delete(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            return
        self.bus.publish("task.record", {"command": "delete", "name": item.text()})
        self.refresh()

    def _export_csv(self) -> None:
        metrics = _service(self.services, "metrics")
        path, _ = QFileDialog.getSaveFileName(self, "Save CSV report", "evaluation.csv", "CSV (*.csv)")
        if path and metrics is not None:
            metrics.export_csv(path)
            QMessageBox.information(self, "Report", f"Saved {path}")

    def _export_json(self) -> None:
        metrics = _service(self.services, "metrics")
        path, _ = QFileDialog.getSaveFileName(self, "Save JSON report", "evaluation.json", "JSON (*.json)")
        if path and metrics is not None:
            metrics.export_json(path)
            QMessageBox.information(self, "Report", f"Saved {path}")


class PrivacyPanel(QWidget):
    """Consent switches, visible indicators and one-shot local data deletion."""

    def __init__(self, bus: Any, services: Dict[str, Any], config: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.services = services
        self.config = config
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Privacy & consent")
        title.setObjectName("panelTitle")
        root.addWidget(title)
        info = QLabel(
            "Camera and microphone stay off until you grant consent. Everything is stored "
            "on this computer; nothing is uploaded."
        )
        info.setWordWrap(True)
        root.addWidget(info)

        privacy = _service(services, "privacy")
        self.camera = QCheckBox("I allow the camera (eye tracking)")
        self.microphone = QCheckBox("I allow the microphone (voice control)")
        self.camera.setChecked(bool(privacy.consents.get("camera")) if privacy else False)
        self.microphone.setChecked(bool(privacy.consents.get("microphone")) if privacy else False)
        self.camera.toggled.connect(lambda checked: self._consent("camera", checked))
        self.microphone.toggled.connect(lambda checked: self._consent("microphone", checked))
        root.addWidget(self.camera)
        root.addWidget(self.microphone)
        self.indicator = QLabel("Devices idle")
        root.addWidget(self.indicator)

        # Per-person profiles (shared PC).  Switching a person restores their
        # settings but never starts a device -- consent is still required.
        user_title = QLabel("Who is using this computer?")
        user_title.setObjectName("panelTitle")
        root.addWidget(user_title)
        user_form = QFormLayout()
        self.user_combo = QComboBox()
        self.user_combo.setAccessibleName("Active user profile")
        user_form.addRow("Saved person", self.user_combo)
        self.user_name = QLineEdit()
        self.user_name.setPlaceholderText("Name for a new profile")
        user_form.addRow("New person", self.user_name)
        root.addLayout(user_form)
        user_row = QHBoxLayout()
        for text, handler in (
            ("Switch to person", self._switch_user),
            ("Save current settings", self._save_user),
            ("Delete person", self._delete_user),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            user_row.addWidget(button)
        root.addLayout(user_row)
        self.user_status = QLabel("No person saved yet")
        self.user_status.setObjectName("panelDescription")
        root.addWidget(self.user_status)

        # Optional offline face signature, mapped to one of the profiles above.
        # It is a convenience for shared PCs, not authentication: no image is
        # stored and selecting a profile never starts a module.
        face_title = QLabel("Face recognition (optional)")
        face_title.setObjectName("panelTitle")
        root.addWidget(face_title)
        face_info = QLabel(
            "A local numeric face signature can select a saved person. No photo "
            "is stored and no module is switched on."
        )
        face_info.setWordWrap(True)
        root.addWidget(face_info)
        general_cfg = self.config.get("general", {})
        self.face_enabled = QCheckBox("Use the camera to recognise me (opt-in)")
        self.face_enabled.setChecked(bool(general_cfg.get("face_profiles_enabled", False)))
        self.face_enabled.toggled.connect(self._face_toggle)
        root.addWidget(self.face_enabled)
        self.face_startup = QCheckBox("Recognise a person when the dashboard opens")
        self.face_startup.setChecked(bool(general_cfg.get("face_recognize_on_start", False)))
        self.face_startup.toggled.connect(self._face_startup_toggle)
        root.addWidget(self.face_startup)
        self.face_confirm = QCheckBox("Ask before switching profile at startup")
        self.face_confirm.setChecked(bool(general_cfg.get("face_confirm_on_start", True)))
        self.face_confirm.toggled.connect(
            lambda checked: self._set_general("face_confirm_on_start", bool(checked))
        )
        root.addWidget(self.face_confirm)
        face_form = QFormLayout()
        self.face_threshold = QDoubleSpinBox()
        self.face_threshold.setRange(0.80, 0.999)
        self.face_threshold.setSingleStep(0.01)
        self.face_threshold.setDecimals(3)
        self.face_threshold.setValue(float(general_cfg.get("face_match_threshold", 0.95)))
        self.face_threshold.valueChanged.connect(
            lambda value: self._set_general("face_match_threshold", float(value))
        )
        face_form.addRow("Match threshold", self.face_threshold)
        self.face_samples = QSpinBox()
        self.face_samples.setRange(1, 15)
        self.face_samples.setValue(int(general_cfg.get("face_samples", 5)))
        self.face_samples.valueChanged.connect(
            lambda value: self._set_general("face_samples", int(value))
        )
        face_form.addRow("Frames per capture", self.face_samples)
        root.addLayout(face_form)
        face_row = QHBoxLayout()
        for text, handler in (
            ("Enrol face for selected person", self._face_enrol),
            ("Recognise now", self._face_recognize),
            ("Forget face", self._face_forget),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            face_row.addWidget(button)
        root.addLayout(face_row)
        self.face_status = QLabel("No face signatures saved")
        self.face_status.setObjectName("panelDescription")
        root.addWidget(self.face_status)
        self._face_buttons = [
            button for button in self.findChildren(QPushButton)
            if button.text() in {
                "Enrol face for selected person",
                "Recognise now",
                "Forget face",
            }
        ]

        row = QHBoxLayout()
        audit = QPushButton("Export audit log")
        audit.clicked.connect(self._export_audit)
        bundle = QPushButton("Export profile bundle")
        bundle.clicked.connect(self._export_bundle)
        load_bundle = QPushButton("Import profile bundle")
        load_bundle.clicked.connect(self._import_bundle)
        delete = QPushButton("Delete all local data")
        delete.setObjectName("danger")
        delete.clicked.connect(self._delete_all)
        for button in (audit, bundle, load_bundle, delete):
            row.addWidget(button)
        root.addLayout(row)
        root.addStretch(1)

    def _consent(self, kind: str, granted: bool) -> None:
        self.bus.publish("privacy.consent", {"kind": kind, "granted": granted})

    def set_indicator(self, payload: Dict[str, Any]) -> None:
        self.indicator.setText(str(payload.get("indicator", "Devices idle")))

    def set_users(self, payload: Dict[str, Any]) -> None:
        """Refresh the person picker after a save/switch/import."""

        if not isinstance(payload, dict):
            return
        items = payload.get("users", []) if isinstance(payload.get("users", []), list) else []
        active = str(payload.get("active", ""))
        labels = [
            (str(item.get("name") or item.get("id", "")), str(item.get("id", "")))
            for item in items
            if isinstance(item, dict)
        ]
        current = str(self.user_combo.currentData() or "")
        self.user_combo.clear()
        for label, key in labels:
            self.user_combo.addItem(label, key)
        for index, (_label, key) in enumerate(labels):
            if key == (active or current):
                self.user_combo.setCurrentIndex(index)
                break
        self.user_status.setText(
            f"Active person: {self.user_combo.currentText()}" if active else "No person active"
        )

    def _switch_user(self) -> None:
        key = self.user_combo.currentData()
        if key:
            self.bus.publish("user.switch", {"name": str(key)})

    def _save_user(self) -> None:
        name = " ".join(self.user_name.text().split()) or str(self.user_combo.currentText())
        if not name:
            QMessageBox.warning(self, "User profile", "Enter a name first.")
            return
        self.bus.publish("user.save", {"name": name})
        self.user_name.clear()

    def _delete_user(self) -> None:
        key = self.user_combo.currentData()
        if key:
            self.bus.publish("user.delete", {"name": str(key)})

    # ------------------------------------------------------------------
    # Face profiles (all device access stays inside the service)
    # ------------------------------------------------------------------
    def set_faces(self, payload: Dict[str, Any]) -> None:
        """Refresh the opt-in controls and the last recognition message."""

        if not isinstance(payload, dict):
            return
        for control, key in (
            (self.face_enabled, "enabled"),
            (self.face_startup, "recognize_on_start"),
            (self.face_confirm, "confirm_on_start"),
        ):
            value = bool(payload.get(key, False))
            control.blockSignals(True)
            control.setChecked(value)
            control.blockSignals(False)
        busy = bool(payload.get("busy", False))
        for button in getattr(self, "_face_buttons", []):
            button.setEnabled(not busy)
        entries = payload.get("profiles", []) if isinstance(payload.get("profiles", []), list) else []
        names = [
            str(item.get("name") or item.get("id", ""))
            for item in entries
            if isinstance(item, dict)
        ]
        text = "Snimljena lica: " + ", ".join(names) if names else "No face signatures saved"
        message = str(payload.get("message", ""))
        self.face_status.setText(f"{text} — {message}" if message else text)

    def _face_toggle(self, checked: bool) -> None:
        face = _service(self.services, "face_profiles")
        if face is not None:
            self.bus.publish("face.enabled", {"enabled": bool(checked)})
        else:  # keep the config honest even without the service (unit tests)
            self.config.setdefault("general", {})["face_profiles_enabled"] = bool(checked)

    def _face_startup_toggle(self, checked: bool) -> None:
        self._set_general("face_recognize_on_start", bool(checked))

    def _set_general(self, key: str, value: Any) -> None:
        """Persist an advanced face setting in the live config dictionary."""

        self.config.setdefault("general", {})[key] = value
        face = _service(self.services, "face_profiles")
        if face is not None:
            face.publish_state()

    def _face_ready(self) -> bool:
        """Both independent opt-ins are required before the camera may open."""

        if not self.face_enabled.isChecked():
            self.face_status.setText("First enable camera recognition (opt-in).")
            return False
        if not self.camera.isChecked():
            self.face_status.setText("First allow the camera on this page.")
            return False
        return True

    def _face_selected(self) -> str:
        return str(self.user_combo.currentData() or self.user_combo.currentText() or "").strip()

    def _face_enrol(self) -> None:
        if not self._face_ready():
            return
        name = self._face_selected()
        if not name:
            QMessageBox.warning(self, "Face recognition", "Save a person profile first.")
            return
        self.bus.publish("face.enroll", {"name": name})

    def _face_recognize(self) -> None:
        if self._face_ready():
            self.bus.publish("face.recognize", {})

    def _face_forget(self) -> None:
        name = self._face_selected()
        if name:
            self.bus.publish("face.delete", {"name": name})

    def _export_audit(self) -> None:
        audit = _service(self.services, "audit_log")
        path, _ = QFileDialog.getSaveFileName(self, "Export audit log", "audit.jsonl", "JSONL (*.jsonl)")
        if path and audit is not None:
            audit.export(path)

    def _export_bundle(self) -> None:
        from core.config_tools import export_bundle

        path, _ = QFileDialog.getSaveFileName(self, "Export profile bundle", "profile-bundle.json", "JSON (*.json)")
        if not path:
            return
        profiles = _service(self.services, "context_profiles")
        users = _service(self.services, "user_profiles")
        export_bundle(
            path,
            self.config,
            profiles.profiles if profiles is not None else {},
            users.users if users is not None else {},
        )

    def _import_bundle(self) -> None:
        from core.config_tools import import_bundle, read_bundle_users

        path, _ = QFileDialog.getOpenFileName(self, "Import profile bundle", "", "JSON (*.json)")
        if not path:
            return
        try:
            config, profiles = import_bundle(path)
            users = read_bundle_users(path)
            self.config.clear()
            self.config.update(config)
            self.bus.publish("context.load_bundle", {"profiles": profiles})
            self.bus.publish("user.load_bundle", {"users": users})
            QMessageBox.information(self, "Bundle", "Profile bundle imported.")
        except ValueError as exc:
            QMessageBox.warning(self, "Bundle", str(exc))

    def _delete_all(self) -> None:
        answer = QMessageBox.question(
            self,
            "Delete local data",
            "Delete recordings, profiles, face signatures, form values, audit log and voice training from this computer?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.bus.publish("privacy.delete_all", {})


class AssistantPanel(QWidget):
    """What-next help, focus mode, local form filler and captioned demo."""

    def __init__(self, bus: Any, services: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.services = services
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("What can I do now?")
        title.setObjectName("panelTitle")
        root.addWidget(title)

        row = QHBoxLayout()
        what_next = QPushButton("What next? (Alt+H)")
        what_next.clicked.connect(lambda: bus.publish("help.what_next", {}))
        focus = QPushButton("Focus mode")
        focus.setCheckable(True)
        focus.toggled.connect(lambda checked: bus.publish("help.focus_mode", {"enabled": checked}))
        root.addWidget(what_next)
        root.addWidget(focus)
        root.addLayout(row)

        self.suggestions = QPlainTextEdit()
        self.suggestions.setAccessibleName("Help suggestions")
        self.suggestions.setReadOnly(True)
        root.addWidget(self.suggestions, 1)

        form_row = QHBoxLayout()
        self.form_editor = QPlainTextEdit()
        self.form_editor.setAccessibleName("Form values JSON")
        self.form_editor.setPlaceholderText('{"Ime": "Ana", "Prezime": "Horvat"}')
        filler = _service(services, "form_filler")
        if filler is not None:
            self.form_editor.setPlainText(json.dumps(filler.values, indent=2, ensure_ascii=False))
        form_row.addWidget(self.form_editor)
        actions = QVBoxLayout()
        save_values = QPushButton("Save values")
        save_values.clicked.connect(self._save_values)
        fill_button = QPushButton("Fill form")
        fill_button.clicked.connect(lambda: self._fill_values())
        actions.addWidget(save_values)
        actions.addWidget(fill_button)
        form_row.addLayout(actions)
        root.addLayout(form_row)

        demo_row = QHBoxLayout()
        demo_start = QPushButton("Start demo with captions")
        demo_start.clicked.connect(lambda: bus.publish("simulation.start", {}))
        demo_stop = QPushButton("Stop demo")
        demo_stop.clicked.connect(lambda: bus.publish("simulation.stop", {}))
        demo_row.addWidget(demo_start)
        demo_row.addWidget(demo_stop)
        root.addLayout(demo_row)

    def set_suggestions(self, payload: Dict[str, Any]) -> None:
        items = payload.get("items", []) if isinstance(payload, dict) else []
        self.suggestions.setPlainText("\n".join(f"• {item}" for item in items))

    def _save_values(self) -> None:
        filler = _service(self.services, "form_filler")
        try:
            values = json.loads(self.form_editor.toPlainText())
            if not isinstance(values, dict):
                raise ValueError("Expected a JSON object")
        except (ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Form values", str(exc))
            return
        if filler is not None:
            filler.clear()
            for label, value in values.items():
                filler.set_value(label, value, persist=False)
            filler.save()

    def _fill_values(self) -> None:
        self._save_values()
        self.bus.publish("form.fill", {})


class GazeKeyboardPanel(QWidget):
    """Small on-screen keyboard usable with dwell or a switch."""

    KEYS: tuple[str, ...] = tuple("abcdefghijklmnopqrstuvwxyz") + (" ", "BACKSPACE", "PREDICT", "ENTER")

    def __init__(self, bus: Any, services: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.services = services
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Gaze keyboard")
        title.setObjectName("panelTitle")
        root.addWidget(title)
        self.text_label = QLabel("Text: —")
        self.text_label.setStyleSheet("font-size: 18px;")
        root.addWidget(self.text_label)
        self.prediction_label = QLabel("Suggestions: —")
        root.addWidget(self.prediction_label)

        from PyQt6.QtWidgets import QGridLayout

        grid = QGridLayout()
        for index, key in enumerate(self.KEYS):
            button = QPushButton(key if key not in ("BACKSPACE", "PREDICT", "ENTER") else key.title())
            button.setMinimumHeight(38)
            button.clicked.connect(lambda checked=False, k=key: self.bus.publish("keyboard.append", {"text": k}))
            grid.addWidget(button, index // 7, index % 7)
        root.addLayout(grid)
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.bus.publish("keyboard.clear", {}))
        root.addWidget(clear)
        keyboard = _service(services, "gaze_keyboard")
        if keyboard is not None:
            self.text_label.setText(f"Text: {keyboard.text or '—'}")
            self.prediction_label.setText("Suggestions: " + ", ".join(keyboard.predict()[:6]))

    def set_state(self, payload: Dict[str, Any]) -> None:
        self.text_label.setText(f"Text: {payload.get('text', '') or '—'}")
        predictions = payload.get("predictions", [])
        self.prediction_label.setText("Suggestions: " + ", ".join(str(p) for p in predictions[:6]))


def describe_step(step: Dict[str, Any]) -> str:
    """One-line, human-readable summary used in the step list."""

    kind = str(step.get("kind", "?"))
    if kind == "module":
        return f"{str(step.get('action', 'toggle')).title()} module: {step.get('module', '—')}"
    if kind == "profile":
        return f"Apply profile: {step.get('app', '—')}"
    if kind == "task":
        return f"Replay task: {step.get('name', '—')}"
    if kind == "app":
        return f"{str(step.get('action', 'launch')).title()}: {step.get('target', '—')}"
    if kind == "say":
        text = str(step.get("text", "")).replace("\n", " ")
        return f"Say: {text[:60]}"
    if kind == "action":
        return f"Action: {step.get('action', '—')} — {step.get('description', '')}"[:72]
    if kind == "bus":
        return f"Publish: {step.get('topic', '—')}"
    if kind == "delay":
        try:
            seconds = float(step.get("seconds", 0))
        except (TypeError, ValueError):
            seconds = 0.0
        return f"Wait {seconds:g} s"
    return f"Unknown step: {kind}"


class RoutineStepEditor(QWidget):
    """Form for one recipe step; no JSON typing needed for common cases."""

    changed = pyqtSignal()
    KINDS = ("module", "profile", "task", "app", "say", "action", "bus", "delay")
    HINTS = {
        "module": "Start, stop or toggle an assistive module.",
        "profile": "Apply the saved settings for a focused application.",
        "task": "Replay a previously recorded task.",
        "app": "Launch an application or give it focus.",
        "say": "Speak a short prompt through the reader.",
        "action": "Send a generic action through the shared executor.",
        "bus": "Publish an event to another module (advanced).",
        "delay": "Pause between two steps.",
    }

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._fields: Dict[str, Any] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.kind = QComboBox()
        self.kind.setAccessibleName("Step type")
        self.kind.addItems(self.KINDS)
        self.kind.currentTextChanged.connect(self._rebuild)
        self.kind.currentTextChanged.connect(self.changed.emit)
        root.addWidget(self.kind)
        self.hint = QLabel(self.HINTS["module"])
        self.hint.setObjectName("panelDescription")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        self.form = QFormLayout()
        root.addLayout(self.form)
        self._rebuild()

    # ------------------------------------------------------------------
    def _rebuild(self) -> None:
        while self.form.count():
            item = self.form.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._fields.clear()
        kind = self.kind.currentText()
        self.hint.setText(self.HINTS.get(kind, ""))
        for key, label, widget in self._widgets_for(kind):
            self.form.addRow(label, widget)
            self._fields[key] = widget
            # Every edit updates the live preview; without these connections
            # the JSON pane would lag behind what the user typed.
            if isinstance(widget, QComboBox):
                widget.currentTextChanged.connect(self.changed.emit)
            elif isinstance(widget, QDoubleSpinBox):
                widget.valueChanged.connect(self.changed.emit)
            elif isinstance(widget, QPlainTextEdit):
                widget.textChanged.connect(self.changed.emit)
            else:
                widget.textChanged.connect(self.changed.emit)
        # The form is rebuilt when the step type changes, so screen-reader
        # names and buddy labels must be applied to the new widgets as well.
        from .accessibility import apply_accessibility

        apply_accessibility(self)

    @staticmethod
    def _json_box(value: Any = None) -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setMaximumHeight(64)
        box.setPlainText(json.dumps(value, ensure_ascii=False) if value not in (None, "") else "")
        return box

    def _widgets_for(self, kind: str) -> List[tuple[str, str, Any]]:
        if kind == "module":
            action = QComboBox()
            action.addItems(["start", "stop", "toggle"])
            return [("action", "Action", action), ("module", "Module id", QLineEdit())]
        if kind == "profile":
            return [("app", "Application name", QLineEdit())]
        if kind == "task":
            return [("name", "Recorded task name", QLineEdit())]
        if kind == "app":
            action = QComboBox()
            action.addItems(["launch", "focus"])
            return [("action", "Action", action), ("target", "Target", QLineEdit())]
        if kind == "say":
            return [("text", "Text to speak", QLineEdit())]
        if kind == "action":
            try:
                from core.action_executor import SUPPORTED_ACTIONS
            except Exception:
                SUPPORTED_ACTIONS = ("invoke", "click", "type", "scroll", "hotkey")
            action = QComboBox()
            action.addItems(list(SUPPORTED_ACTIONS))
            return [
                ("action", "Action", action),
                ("description", "Description", QLineEdit()),
                ("kwargs", "Arguments (JSON)", self._json_box({})),
            ]
        if kind == "bus":
            return [
                ("topic", "Bus topic", QLineEdit()),
                ("payload", "Payload (JSON)", self._json_box({})),
            ]
        seconds = QDoubleSpinBox()
        seconds.setRange(0.0, 60.0)
        seconds.setSingleStep(0.5)
        seconds.setSuffix(" s")
        return [("seconds", "Seconds", seconds)]

    # ------------------------------------------------------------------
    def step(self) -> Dict[str, Any]:
        """Current form state as a recipe step; raises ValueError on bad JSON."""

        step: Dict[str, Any] = {"kind": self.kind.currentText()}
        for key, widget in self._fields.items():
            if isinstance(widget, QComboBox):
                value: Any = widget.currentText()
            elif isinstance(widget, QDoubleSpinBox):
                value = widget.value()
            elif isinstance(widget, QPlainTextEdit):
                raw = widget.toPlainText().strip()
                if not raw:
                    continue
                try:
                    value = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON for '{key}': {exc.msg}") from exc
            else:
                value = widget.text().strip()
            if value != "" and value is not None:
                step[key] = value
        return step

    def set_step(self, step: Dict[str, Any]) -> None:
        kind = str(step.get("kind", "say"))
        if kind not in self.KINDS:
            kind = "say"
        if self.kind.currentText() != kind:
            self.kind.setCurrentText(kind)  # triggers _rebuild
        for key, widget in self._fields.items():
            value = step.get(key, "")
            if isinstance(widget, QComboBox):
                if str(value) in [widget.itemText(i) for i in range(widget.count())]:
                    widget.setCurrentText(str(value))
            elif isinstance(widget, QDoubleSpinBox):
                try:
                    widget.setValue(float(value or 0))
                except (TypeError, ValueError):
                    widget.setValue(0.0)
            elif isinstance(widget, QPlainTextEdit):
                widget.setPlainText(
                    json.dumps(value, ensure_ascii=False)
                    if isinstance(value, (dict, list))
                    else str(value or "")
                )
            else:
                widget.setText(str(value or ""))


class RoutinesPanel(QWidget):
    """Edit and run local recipes triggered manually, by time, app or hotkey."""

    TRIGGERS = ("manual", "time", "app", "hotkey")

    def __init__(self, bus: Any, services: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.services = services
        self._steps: List[Dict[str, Any]] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Routines")
        title.setObjectName("panelTitle")
        root.addWidget(title)
        hint = QLabel(
            "A routine chains existing actions — start a module, apply a profile, "
            "replay a task, say something. Definitions stay in assets/routines.json."
        )
        hint.setObjectName("panelDescription")
        hint.setWordWrap(True)
        root.addWidget(hint)

        form = QFormLayout()
        self.name_input = QLineEdit("jutro")
        form.addRow("Routine id", self.name_input)
        self.trigger = QComboBox()
        self.trigger.addItems(self.TRIGGERS)
        form.addRow("Trigger", self.trigger)
        self.at_input = QLineEdit("08:00")
        form.addRow("Time (HH:MM)", self.at_input)
        self.app_input = QLineEdit()
        self.app_input.setPlaceholderText("Focused application name (substring)")
        form.addRow("Application", self.app_input)
        self.enabled_check = QCheckBox("Enabled")
        self.enabled_check.setChecked(True)
        form.addRow("", self.enabled_check)
        root.addLayout(form)

        # Visual step composer: the list is the authoritative recipe, the form
        # below edits one step and the read-only pane previews the saved JSON.
        # Users never have to type JSON, but advanced users can still copy it.
        steps_title = QLabel("Steps")
        steps_title.setObjectName("panelTitle")
        root.addWidget(steps_title)
        steps_row = QHBoxLayout()
        self.steps_list = QListWidget()
        self.steps_list.setAccessibleName("Routine steps")
        self.steps_list.setToolTip("Select a step to edit it")
        self.steps_list.currentRowChanged.connect(self._load_step)
        steps_row.addWidget(self.steps_list, 1)
        step_buttons = QVBoxLayout()
        for text, handler in (
            ("Add step", self._add_step),
            ("Update step", self._update_step),
            ("Remove step", self._remove_step),
            ("Move up", lambda: self._move_step(-1)),
            ("Move down", lambda: self._move_step(1)),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            step_buttons.addWidget(button)
        step_buttons.addStretch(1)
        steps_row.addLayout(step_buttons)
        root.addLayout(steps_row, 1)

        self.step_editor = RoutineStepEditor(self)
        self.step_editor.changed.connect(self._refresh_preview)
        root.addWidget(self.step_editor)

        preview_label = QLabel("JSON preview (read only)")
        preview_label.setObjectName("panelDescription")
        root.addWidget(preview_label)
        self.steps_editor = QPlainTextEdit()
        self.steps_editor.setAccessibleName("Routine JSON preview")
        self.steps_editor.setReadOnly(True)
        self.steps_editor.setMaximumHeight(90)
        root.addWidget(self.steps_editor)

        actions = QHBoxLayout()
        for text, handler in (
            ("Save", self._save),
            ("Run", self._run),
            ("Toggle", self._toggle),
            ("Delete", self._delete),
            ("Refresh", self.refresh),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            actions.addWidget(button)
        root.addLayout(actions)

        self.state_label = QLabel("No routine running")
        root.addWidget(self.state_label)
        self.list_widget = QListWidget()
        self.list_widget.setAccessibleName("Saved routines")
        self.list_widget.currentTextChanged.connect(self._show)
        root.addWidget(self.list_widget)
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        manager = _service(self.services, "routines")
        self.list_widget.clear()
        if manager is None:
            self.state_label.setText("Routine service is not available in this session.")
            return
        self.list_widget.addItems(manager.names())

    def set_routines(self, payload: Dict[str, Any]) -> None:
        items = payload.get("routines", []) if isinstance(payload, dict) else []
        names = [
            str(item.get("id", ""))
            for item in items
            if isinstance(item, dict) and item.get("id")
        ]
        current = self.list_widget.currentItem()
        selected = current.text() if current is not None else ""
        self.list_widget.clear()
        self.list_widget.addItems(names)
        if selected in names:
            self.list_widget.setCurrentRow(names.index(selected))

    def set_state(self, payload: Dict[str, Any]) -> None:
        if payload.get("running"):
            self.state_label.setText(f"Running {payload.get('name', 'routine')}…")
        elif "executed" in payload:
            self.state_label.setText(
                f"{payload.get('name', 'Routine')}: "
                f"{payload.get('executed', 0)}/{payload.get('total', 0)} steps done"
            )

    # ------------------------------------------------------------------
    # Visual step editing
    # ------------------------------------------------------------------
    def _set_steps(self, steps: List[Dict[str, Any]], select: int = 0) -> None:
        """Replace the recipe and repaint the readable + JSON previews."""

        self._steps = [dict(step) for step in steps if isinstance(step, dict)]
        self.steps_list.clear()
        self.steps_list.addItems([describe_step(step) for step in self._steps])
        if self._steps:
            self.steps_list.setCurrentRow(min(max(select, 0), len(self._steps) - 1))
        self._refresh_preview()

    def _load_step(self, row: int) -> None:
        if 0 <= row < len(self._steps):
            self.step_editor.set_step(self._steps[row])

    def _refresh_preview(self, *_args: Any) -> None:
        """Keep the read-only JSON in sync with committed steps + current draft."""

        steps = [dict(step) for step in self._steps]
        try:
            draft = self.step_editor.step()
        except ValueError:
            draft = {}
        if len(draft) > 1:  # more than just {"kind": ...} → real user input
            row = self.steps_list.currentRow()
            if 0 <= row < len(steps):
                steps[row] = draft
            else:
                steps.append(draft)
        self.steps_editor.setPlainText(json.dumps(steps, indent=2, ensure_ascii=False))

    def _step_from_editor(self) -> Optional[Dict[str, Any]]:
        """Validate the form and return a step, or None with a user message."""

        try:
            step = self.step_editor.step()
        except ValueError as exc:
            QMessageBox.warning(self, "Routine step", str(exc))
            return None
        if len(step) < 2:
            QMessageBox.warning(
                self, "Routine step", "Fill in at least one field for this step."
            )
            return None
        return step

    def _add_step(self) -> None:
        """Append the form contents as a new step at the end of the recipe."""

        step = self._step_from_editor()
        if step is None:
            return
        self._steps.append(step)
        self._set_steps(self._steps, select=len(self._steps) - 1)

    def _update_step(self) -> None:
        """Replace the selected step; if nothing is selected, add it."""

        step = self._step_from_editor()
        if step is None:
            return
        row = self.steps_list.currentRow()
        if 0 <= row < len(self._steps):
            self._steps[row] = step
            self._set_steps(self._steps, select=row)
        else:
            self._steps.append(step)
            self._set_steps(self._steps, select=len(self._steps) - 1)

    def _remove_step(self) -> None:
        row = self.steps_list.currentRow()
        if 0 <= row < len(self._steps):
            self._steps.pop(row)
            self._set_steps(self._steps, select=row)

    def _move_step(self, delta: int) -> None:
        row = self.steps_list.currentRow()
        target = row + delta
        if 0 <= row < len(self._steps) and 0 <= target < len(self._steps):
            self._steps[row], self._steps[target] = self._steps[target], self._steps[row]
            self._set_steps(self._steps, select=target)

    # ------------------------------------------------------------------
    def _selected(self) -> str:
        item = self.list_widget.currentItem()
        return item.text() if item is not None else ""

    def _show(self, name: str) -> None:
        manager = _service(self.services, "routines")
        if manager is None or not name:
            return
        routine = manager.get(name)
        if routine is None:
            return
        trigger = dict(routine.get("trigger", {}) or {})
        self.name_input.setText(name)
        self.trigger.setCurrentText(str(trigger.get("type", "manual")))
        self.at_input.setText(str(trigger.get("at", "")))
        self.app_input.setText(str(trigger.get("app", "")))
        self.enabled_check.setChecked(bool(routine.get("enabled", True)))
        self._set_steps(list(routine.get("steps", []) or []))

    def _definition(self) -> Optional[tuple[str, Dict[str, Any]]]:
        key = " ".join(self.name_input.text().split()).casefold()
        if not key:
            QMessageBox.warning(self, "Routine", "Enter a routine id first.")
            return None
        # The visual list is authoritative; an unpublished draft in the form is
        # folded in as well so typing a step and pressing Save never loses it.
        steps = [dict(step) for step in self._steps]
        try:
            draft = self.step_editor.step()
        except ValueError as exc:
            QMessageBox.warning(self, "Routine step", str(exc))
            return None
        if len(draft) > 1:
            row = self.steps_list.currentRow()
            if 0 <= row < len(steps):
                steps[row] = draft
            else:
                steps.append(draft)
        self._set_steps(steps, select=max(self.steps_list.currentRow(), 0))
        definition = {
            "name": self.name_input.text().strip(),
            "enabled": self.enabled_check.isChecked(),
            "trigger": {
                "type": self.trigger.currentText(),
                "at": self.at_input.text().strip(),
                "app": self.app_input.text().strip(),
            },
            "steps": steps,
        }
        return key, definition

    def _save(self) -> None:
        definition = self._definition()
        if definition is not None:
            self.bus.publish("routine.save", {"name": definition[0], "routine": definition[1]})
            self.refresh()

    def _run(self) -> None:
        name = self._selected() or self.name_input.text().strip()
        if name:
            self.bus.publish("routine.run", {"name": name})

    def _toggle(self) -> None:
        name = self._selected()
        if name:
            self.bus.publish("routine.toggle", {"name": name})

    def _delete(self) -> None:
        name = self._selected()
        if name:
            self.bus.publish("routine.delete", {"name": name})
            self.refresh()
