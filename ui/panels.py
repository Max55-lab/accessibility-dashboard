"""Concrete control panels for the four built-in adapters.

Every panel subclasses the generic :class:`ui.module_panel.ModulePanel` and
only declares its module-specific widgets.  The main window remains unaware of
adapter internals.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .module_panel import ModulePanel


class EyePanel(ModulePanel):
    """Eye tracking configuration plus calibration wizard launch."""

    def __init__(self, module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(module, parent)
        cfg = module.effective_settings()

        self.add_spin("camera_index", "Camera index", 0, 8, int(cfg["camera_index"]))
        self.add_spin("width", "Capture width", 320, 1920, int(cfg["width"]), "px")
        self.add_spin("height", "Capture height", 240, 1080, int(cfg["height"]), "px")
        self.add_spin("fps", "Frame rate", 5, 60, int(cfg["fps"]), "fps")
        self.add_slider("sensitivity", "Cursor sensitivity", 0.2, 4.0, float(cfg["sensitivity"]), 10, "×")
        self.add_slider("smoothing", "Smoothing (lower = steadier)", 0.2, 5.0, float(cfg["smoothing"]), 10)
        self.add_slider("blink_threshold", "Blink threshold (EAR)", 0.10, 0.35, float(cfg["blink_threshold"]), 100)
        self.add_directory("model_path", "Face landmarker model", str(cfg.get("model_path") or ""))
        self.add_combo(
            "click_mode",
            "Click method",
            ["dwell", "double_blink", "both", "none"],
            str(cfg["click_mode"]),
        )
        self.add_spin("dwell_ms", "Dwell time", 300, 3000, int(cfg["dwell_ms"]), "ms")
        self.add_slider("dwell_radius", "Dwell radius", 0.01, 0.2, float(cfg["dwell_radius"]), 100)
        self.add_check("cursor_enabled", "Move cursor with gaze", bool(cfg["cursor_enabled"]))
        self.add_check("preview", "Show camera preview", bool(cfg["preview"]))
        self.add_combo(
            "monitor_mode",
            "Gaze target display",
            ["primary", "virtual"],
            str(cfg.get("monitor_mode", "primary")),
        )
        self.add_check("gesture_actions", "Enable gaze gesture actions", bool(cfg["gesture_actions"]))
        self.add_check("auto_recalibrate", "Offer re-calibration on drift", bool(cfg.get("auto_recalibrate", True)))
        self.add_spin("drift_edge_seconds", "Drift detection time", 2, 30, int(cfg.get("drift_edge_seconds", 6.0)), "s")
        self.add_slider("rest_after_minutes", "Rest reminder after", 0.0, 60.0, float(cfg.get("rest_after_minutes", 20.0)), 1, " min")
        self.add_spin("rest_duration_s", "Rest break length", 5, 120, int(cfg.get("rest_duration_s", 20.0)), "s")
        self.add_check("cross_modal_confirm", "Eye click confirms voice actions", bool(cfg.get("cross_modal_confirm", True)))

        row = QHBoxLayout()
        self.calibrate_button = QPushButton("Calibrate (5 points)")
        self.calibrate_button.clicked.connect(self._request_calibration)
        row.addWidget(self.calibrate_button)
        self.calibration_label = QLabel(
            "Calibrated" if cfg.get("calibration") else "Not calibrated — using default mapping"
        )
        row.addWidget(self.calibration_label, 1)
        holder = QWidget()
        holder.setLayout(row)
        self.add_custom_row("Calibration", holder)

        self.dwell_bar_label = QLabel("Dwell: —")
        self.add_custom_row("Feedback", self.dwell_bar_label)

        self.status_label_gaze = QLabel("Gaze: —")
        self.add_custom_row("Live gaze", self.status_label_gaze)

    # Bus-driven updates -------------------------------------------------
    def set_gaze(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            return
        self.status_label_gaze.setText(
            f"gaze ({payload.get('x', 0):.2f}, {payload.get('y', 0):.2f})  "
            f"direction: {payload.get('direction', '—')}  "
            f"blink: {'yes' if payload.get('blink') else 'no'}"
        )

    def set_dwell(self, payload: Dict[str, Any]) -> None:
        progress = float(payload.get("progress", 0)) if isinstance(payload, dict) else 0.0
        filled = int(progress * 20)
        self.dwell_bar_label.setText("Dwell: [" + "#" * filled + "·" * (20 - filled) + f"] {progress:.0%}")

    def set_calibrated(self, done: bool) -> None:
        self.calibration_label.setText("Calibrated ✓" if done else "Calibration cancelled")

    def _request_calibration(self) -> None:
        from .calibration_dialog import CalibrationDialog

        dialog = CalibrationDialog(self.module, self)
        dialog.calibration_complete.connect(self.set_calibrated)
        dialog.show()
        dialog.raise_()


class VoicePanel(ModulePanel):
    """Vosk model selection, language and editable JSON command list."""

    def __init__(self, module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(module, parent)
        cfg = module.effective_settings()

        self.add_directory("model_path", "Vosk model path", str(cfg["model_path"]))
        self.add_combo(
            "language",
            "Language / model",
            ["sr-RS", "hr-HR", "bs-BA", "en-US", "de-DE", "fr-FR", "es-ES"],
            str(cfg["language"]),
        )
        self.add_combo("device_index", "Microphone", ["default", "0", "1", "2"], str(cfg.get("device_index") or "default"))
        self.add_spin("samplerate", "Sample rate", 8000, 48000, int(cfg["samplerate"]), "Hz")
        self.add_check("use_grammar", "Restrict to command grammar", bool(cfg["use_grammar"]))
        self.add_check("dynamic_grammar", "Add live UI labels to grammar", bool(cfg.get("dynamic_grammar", True)))
        self.add_check("adaptive_confidence", "Learn my voice (confidence gate)", bool(cfg.get("adaptive_confidence", False)))
        self.add_slider("min_confidence", "Minimum confidence", 0.05, 0.95, float(cfg.get("min_confidence", 0.45)), 100)
        # Wake word keeps the microphone truly hands-free; the phrase is added
        # to the same Vosk grammar, so no second model or network call is made.
        self.add_check("wake_word", "Activate by wake word", bool(cfg.get("wake_word", False)))
        self.wake_phrases = self.add_line(
            "wake_phrases_display",
            "Wake phrases (comma separated)",
            ", ".join(str(value) for value in cfg.get("wake_phrases") or []),
        )
        self.add_spin(
            "wake_timeout_s", "Listen after wake (seconds)", 1, 30,
            int(cfg.get("wake_timeout_s", 6)), "s",
        )

        self.commands_editor = QPlainTextEdit()
        self.commands_editor.setAccessibleName("Voice command definitions")
        commands = cfg.get("commands")
        if not commands:
            from modules.voice_control.commands import BUILTIN_COMMANDS

            commands = list(BUILTIN_COMMANDS)
        self.commands_editor.setPlainText(json.dumps(commands, indent=2, ensure_ascii=False))
        self.commands_editor.setMinimumHeight(180)
        self.add_custom_row("Commands (JSON)", self.commands_editor)

        self.transcript_label = QLabel("Listening: —")
        self.add_custom_row("Last phrase", self.transcript_label)

    def current_settings(self) -> Dict[str, Any]:
        settings = super().current_settings()
        # The editor shows a comma-separated list; the adapter consumes a list.
        settings.pop("wake_phrases_display", None)
        settings["wake_phrases"] = [
            phrase.strip() for phrase in self.wake_phrases.text().split(",") if phrase.strip()
        ]
        try:
            commands = json.loads(self.commands_editor.toPlainText())
            if isinstance(commands, list):
                settings["commands"] = commands
        except json.JSONDecodeError as exc:
            # Keep the previous command set; show the error in the status area.
            self.set_status(self.module.state.value, f"Invalid command JSON: {exc.msg}")
            settings["commands"] = self.module.settings.get("commands")
        device = settings.get("device_index")
        settings["device_index"] = None if device in ("default", "") else device
        return settings

    def set_transcript(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            return
        marker = "●" if payload.get("final") else "…"
        self.transcript_label.setText(f"{marker} {payload.get('text', '')}")


class ReaderPanel(ModulePanel):
    """Accessibility backend selection, TTS and manual read actions."""

    def __init__(self, module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(module, parent)
        cfg = module.effective_settings()

        self.add_combo(
            "backend",
            "Accessibility backend",
            ["auto", "uia", "atspi", "ax", "qt"],
            str(cfg["backend"]),
        )
        self.add_check("tts_enabled", "Text-to-speech", bool(cfg["tts_enabled"]))
        self.add_slider("rate", "Speech rate", 80, 300, int(cfg["rate"]), 1, " wpm")
        self.add_slider("volume", "Volume", 0.0, 1.0, float(cfg["volume"]), 100)
        self.add_check("read_focus_on_change", "Announce focus changes", bool(cfg["read_focus_on_change"]))
        self.add_check("read_hovered", "Enable read hovered text", bool(cfg["read_hovered"]))
        self.add_check("braille_enabled", "BRLTTY braille output", bool(cfg.get("braille_enabled", False)))
        self.add_spin("poll_ms", "Focus poll interval", 200, 3000, int(cfg["poll_ms"]), "ms")

        # Speech delegation: avoids two voices when the user already runs a
        # screen reader.  "off" keeps the dashboard's own pyttsx3 voice.
        self.delegate_combo = self.add_combo(
            "speech_delegate",
            "Use existing screen reader",
            ["auto", "nvda", "orca", "off"],
            str(cfg.get("speech_delegate", "auto")),
        )
        self.add_line("nvda_dll", "NVDA client DLL (optional)", str(cfg.get("nvda_dll", "")))
        self.add_check(
            "critical_local_fallback",
            "Local voice for critical messages (JAWS/VoiceOver)",
            bool(cfg.get("critical_local_fallback", True)),
        )
        self.voice_label = QLabel("Active voice: local (no external reader detected)")
        self.voice_label.setObjectName("panelDescription")
        self.add_custom_row("Active voice", self.voice_label)

        row = QHBoxLayout()
        read_focus = QPushButton("Read focused element")
        read_focus.clicked.connect(lambda: module.read_focused())
        say_hello = QPushButton("Test voice")
        say_hello.clicked.connect(lambda: module.say("Accessibility dashboard voice test"))
        row.addWidget(read_focus)
        row.addWidget(say_hello)
        holder = QWidget()
        holder.setLayout(row)
        self.add_custom_row("Actions", holder)

        self.focus_label = QLabel("Focus: —")
        self.add_custom_row("Last element", self.focus_label)

    def set_focus(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            return
        self.focus_label.setText(
            f"{payload.get('role', '')}: {payload.get('name', '')} {payload.get('value', '')}".strip()
        )

    def set_speech_status(self, payload: Dict[str, Any]) -> None:
        """Show which voice owns announcements after start/configure."""

        if not isinstance(payload, dict):
            return
        backend = str(payload.get("backend", "local"))
        delegate = str(payload.get("delegate", ""))
        if delegate:
            # Voice commands and the cycle hotkey change the mode outside this
            # form; keep the visible setting in sync with the applied value.
            index = self.delegate_combo.findText(delegate)
            if index >= 0 and self.delegate_combo.currentIndex() != index:
                self.delegate_combo.setCurrentIndex(index)
        if payload.get("external"):
            text = f"Active voice: {backend} (dashboard speech delegated)"
        else:
            text = "Active voice: local (no external reader detected)"
        self.voice_label.setText(text)


class SwitchPanel(ModulePanel):
    """Scanning speed, switch key and manual scan controls."""

    def __init__(self, module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(module, parent)
        cfg = module.effective_settings()

        self.add_slider("scan_interval_ms", "Scan interval", 200, 3000, int(cfg["scan_interval_ms"]), 50, " ms")
        self.add_combo(
            "switch_key",
            "Switch key",
            ["space", "enter", "tab", "ctrl", "alt", "a", "s"],
            str(cfg["switch_key"]),
        )
        self.add_check("wrap", "Wrap around at end", bool(cfg["wrap"]))
        self.add_check("speak_labels", "Speak highlighted label", bool(cfg["speak_labels"]))
        self.add_check("pause_on_select", "Pause after selection", bool(cfg["pause_on_select"]))
        self.add_combo(
            "switch_source",
            "Switch source",
            ["key", "head_nod", "sip_puff", "foot_pedal", "gamepad"],
            str(cfg.get("switch_source", "key")),
        )
        self.add_check("cross_modal_confirm", "Confirm voice actions with switch", bool(cfg.get("cross_modal_confirm", True)))

        row = QHBoxLayout()
        refresh = QPushButton("Refresh targets")
        refresh.clicked.connect(lambda: module.refresh_targets())
        next_btn = QPushButton("Next →")
        next_btn.clicked.connect(lambda: module.next())
        prev_btn = QPushButton("← Previous")
        prev_btn.clicked.connect(lambda: module.previous())
        select_btn = QPushButton("Select")
        select_btn.setObjectName("danger")
        select_btn.clicked.connect(lambda: module.select())
        for button in (prev_btn, next_btn, select_btn, refresh):
            row.addWidget(button)
        holder = QWidget()
        holder.setLayout(row)
        self.add_custom_row("Scan controls", holder)

        self.highlight_label = QLabel("Highlight: —")
        self.highlight_label.setStyleSheet("font-size: 16px; font-weight: 700; color: #ffcc66;")
        self.add_custom_row("Current target", self.highlight_label)

    def set_highlight(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            return
        index, count = payload.get("index", -1), payload.get("count", 0)
        label = payload.get("label", "")
        self.highlight_label.setText(f"[{index + 1}/{count}] {label}" if index >= 0 else "Highlight: —")
