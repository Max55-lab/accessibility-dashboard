"""Global settings: hotkeys, accessibility, safety and config import/export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config_tools import export_config, import_config
from core.hotkey_manager import normalize_hotkey

from .localization import Localizer


class SettingsDialog(QDialog):
    """Edits hotkeys using the pynput syntax (``alt+v``, ``ctrl+shift+e``)."""

    def __init__(
        self,
        hotkeys: Dict[str, str],
        general: Optional[Dict[str, Any]] = None,
        parent: Optional[QWidget] = None,
        config: Optional[Dict[str, Any]] = None,
        on_import: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Dashboard Settings")
        self.setMinimumWidth(520)
        self._fields: Dict[str, QLineEdit] = {}
        self._general = dict(general or {})
        self._config = config or {}
        self._on_import = on_import

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Global hotkeys (examples: alt+v, ctrl+shift+e, space)"))
        form = QFormLayout()
        labels = {
            "toggle:eye": "Toggle Eye Tracking",
            "toggle:voice": "Toggle Voice Control",
            "toggle:reader": "Toggle Screen Reader",
            "toggle:switch": "Toggle Switch Access",
            "toggle:app_bridge": "Toggle Application Bridge",
            "toggle:app_control": "Toggle App Controls",
            "calibrate": "Open calibration wizard",
            "stop_all": "Stop all modules",
            "emergency_stop": "EMERGENCY STOP (lock input)",
            "undo": "Undo last action",
            "read_screen": "Read active window controls",
            "settings": "Open settings",
        }
        # Keep every binding from config.json editable.  A fixed label list used
        # to drop newer hotkeys (task recording, demo, routines…) on Save because
        # MainWindow replaced the whole hotkeys object with dialog.values().
        for action in hotkeys:
            if action not in labels:
                labels[action] = action.replace("_", " ").replace(":", " → ").title()
        for action, label in labels.items():
            field = QLineEdit(hotkeys.get(action, ""))
            field.setPlaceholderText("unassigned")
            form.addRow(label, field)
            self._fields[action] = field
        root.addLayout(form)

        # ---- general / accessibility ----------------------------------
        root.addWidget(QLabel("General & accessibility"))
        general_form = QFormLayout()
        self.language = QComboBox()
        languages = ["en-US"] + [
            value for value in Localizer.available_languages() if value != "en-US"
        ]
        current_language = str(self._general.get("language") or "en-US")
        if current_language not in languages:
            # Keep an imported/custom locale visible even without a source file;
            # the dashboard stays in English until a translation is added.
            languages.append(current_language)
        self.language.addItems(languages)
        self.language.setCurrentText(current_language)
        general_form.addRow("Interface language (requires a translation file)", self.language)

        self.idle_timeout = QSpinBox()
        self.idle_timeout.setRange(5, 3600)
        self.idle_timeout.setValue(int(self._general.get("idle_timeout_s", 300)))
        general_form.addRow("Idle timeout (seconds)", self.idle_timeout)

        self.ui_scale = QSpinBox()
        self.ui_scale.setRange(80, 200)
        self.ui_scale.setSuffix(" %")
        self.ui_scale.setValue(int(self._general.get("ui_scale_percent", 100)))
        general_form.addRow("Interface scaling", self.ui_scale)

        self.font_family = QComboBox()
        self.font_family.addItem("System default", "")
        self.font_family.addItem("OpenDyslexic (if installed)", "OpenDyslexic")
        installed_fonts = {str(name).casefold() for name in QFontDatabase.families()}
        if "opendyslexic" not in installed_fonts:
            self.font_family.setToolTip(
                "Install the OpenDyslexic font in Windows first, then restart NEXUS ACCESS."
            )
        current_font = str(self._general.get("font_family") or "")
        index = self.font_family.findData(current_font)
        self.font_family.setCurrentIndex(index if index >= 0 else 0)
        general_form.addRow("Reading font", self.font_family)

        self.high_contrast = QCheckBox("High contrast theme")
        self.high_contrast.setChecked(bool(self._general.get("high_contrast", False)))
        general_form.addRow("", self.high_contrast)

        self.reduced_motion = QCheckBox("Reduce motion (menu and tooltip animations)")
        self.reduced_motion.setChecked(bool(self._general.get("reduced_motion", False)))
        general_form.addRow("", self.reduced_motion)

        self.confirm_destructive = QCheckBox("Ask before destructive actions")
        self.confirm_destructive.setChecked(bool(self._general.get("confirm_destructive", True)))
        general_form.addRow("", self.confirm_destructive)

        self.verify_actions = QCheckBox("Verify each action by re-reading the screen")
        self.verify_actions.setChecked(bool(self._general.get("verify_actions", True)))
        general_form.addRow("", self.verify_actions)

        self.dry_run = QCheckBox("Dry run (never execute, only report)")
        self.dry_run.setChecked(bool(self._general.get("dry_run", False)))
        general_form.addRow("", self.dry_run)

        self.pause_heavy = QCheckBox("Pause camera and speech when idle (save battery)")
        self.pause_heavy.setChecked(bool(self._general.get("pause_heavy_on_idle", False)))
        general_form.addRow("", self.pause_heavy)

        self.minimize_to_tray = QCheckBox("Minimize to system tray instead of quitting")
        self.minimize_to_tray.setChecked(bool(self._general.get("minimize_to_tray", False)))
        general_form.addRow("", self.minimize_to_tray)

        self.auto_start = QCheckBox("Start dashboard when I log in (opt-in)")
        self.auto_start.setChecked(bool(self._general.get("auto_start_enabled", False)))
        general_form.addRow("", self.auto_start)

        self.start_modules = QCheckBox("Start enabled modules when dashboard opens")
        self.start_modules.setChecked(bool(self._general.get("start_modules_on_launch", True)))
        general_form.addRow("", self.start_modules)

        self.input_cooldown = QSpinBox()
        self.input_cooldown.setRange(0, 2000)
        self.input_cooldown.setSuffix(" ms")
        self.input_cooldown.setValue(int(self._general.get("input_cooldown_ms", 250)))
        general_form.addRow("Input cooldown (0 disables arbitration)", self.input_cooldown)

        self.show_onboarding = QCheckBox("Show first-steps wizard next start")
        self.show_onboarding.setChecked(not bool(self._general.get("onboarding_done", False)))
        general_form.addRow("", self.show_onboarding)
        root.addLayout(general_form)

        # ---- config import / export -----------------------------------
        io_row = QHBoxLayout()
        export_button = QPushButton("Export config…")
        export_button.clicked.connect(self._export)
        import_button = QPushButton("Import config…")
        import_button.clicked.connect(self._import)
        io_row.addWidget(export_button)
        io_row.addWidget(import_button)
        holder = QWidget()
        holder.setLayout(io_row)
        root.addWidget(holder)

        self.error_label = QLabel("")
        self.error_label.setObjectName("statusError")
        self.error_label.setWordWrap(True)
        root.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        # Translate before naming controls so screen readers announce the
        # language the user actually sees.  Changing the combo updates this
        # dialog immediately; MainWindow applies the choice on Save.
        self.localizer = Localizer(self._general.get("language", ""))
        self.localizer.apply(self)
        self.language.currentTextChanged.connect(self._on_language_changed)
        # Hotkey fields are created from config keys; give each one a name and
        # a buddy label so the settings dialog is keyboard/screen-reader usable.
        from .accessibility import apply_accessibility

        apply_accessibility(self)

    def _on_language_changed(self, language: str) -> None:
        """Restore source labels, then apply the newly selected language."""

        self.localizer.restore(self)
        self.localizer.configure(language)
        self.localizer.apply(self)

    # ------------------------------------------------------------------
    def values(self) -> Dict[str, str]:
        return {action: field.text().strip().lower() for action, field in self._fields.items()}

    def general_values(self) -> Dict[str, Any]:
        return {
            "language": self.language.currentText(),
            "idle_timeout_s": self.idle_timeout.value(),
            "ui_scale_percent": self.ui_scale.value(),
            "font_family": str(self.font_family.currentData() or ""),
            "high_contrast": self.high_contrast.isChecked(),
            "reduced_motion": self.reduced_motion.isChecked(),
            "confirm_destructive": self.confirm_destructive.isChecked(),
            "verify_actions": self.verify_actions.isChecked(),
            "dry_run": self.dry_run.isChecked(),
            "pause_heavy_on_idle": self.pause_heavy.isChecked(),
            "minimize_to_tray": self.minimize_to_tray.isChecked(),
            "auto_start_enabled": self.auto_start.isChecked(),
            "start_modules_on_launch": self.start_modules.isChecked(),
            "input_cooldown_ms": self.input_cooldown.value(),
            "onboarding_done": not self.show_onboarding.isChecked(),
        }

    def snapshot(self) -> Dict[str, Any]:
        """Current dialog state as a full config (used for export)."""

        config = json.loads(json.dumps(self._config)) if self._config else {}
        config.setdefault("general", {}).update(self.general_values())
        config.setdefault("hotkeys", {}).update(self.values())
        return config

    def validate(self) -> bool:
        seen: Dict[frozenset[str], str] = {}
        for action, spec in self.values().items():
            if not spec:
                continue
            try:
                combo = normalize_hotkey(spec)
            except ValueError as exc:
                self.error_label.setText(f"{action}: {exc}")
                return False
            if combo in seen:
                self.error_label.setText(f"Hotkey conflict: '{action}' duplicates '{seen[combo]}'")
                return False
            seen[combo] = action
        self.error_label.setText("")
        return True

    def accept(self) -> None:
        if self.validate():
            super().accept()

    # ------------------------------------------------------------------
    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export configuration", "config-export.json", "JSON (*.json)")
        if not path:
            return
        try:
            export_config(Path(path), self.snapshot())
            QMessageBox.information(self, "Configuration", f"Exported to {path}")
        except OSError as exc:
            self.error_label.setText(f"Export failed: {exc}")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import configuration", "", "JSON (*.json)")
        if not path:
            return
        try:
            imported = import_config(Path(path))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.error_label.setText(f"Import failed: {exc}")
            return
        if QMessageBox.question(
            self, "Import configuration", "Replace current settings with the imported file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        if self._on_import is not None:
            self._on_import(imported)
        self.accept()
