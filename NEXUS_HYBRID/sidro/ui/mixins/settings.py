"""Settings, profiles and the visual theme."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox, QPushButton

from sidro.core.bcs import BCS_LABEL, is_bcs
from sidro.core.voice import voice_availability, voice_keypad
from sidro.ui.widgets import APP_STYLE


class SettingsMixin:
    """Settings, profiles and the visual theme."""

    def _language_name(self) -> str:
        return str(self.store.data.get("language", "English"))

    def _is_bcs(self) -> bool:
        return is_bcs(self._language_name())

    def _interface_in_bcs(self) -> bool:
        """True only when BCS is chosen *and* the separate interface switch is on."""
        return self._is_bcs() and bool(self.store.data.get("bcs_interface", False))

    def _on_bcs_interface_toggled(self, checked: bool) -> None:
        self.store.data["bcs_interface"] = bool(checked)
        self.store.save()
        self._apply_menu_language()

    def _load_settings(self) -> None:
        d = dict(self.store.data)
        self.profile_combo.setCurrentText(str(d.get("profile", "Custom / combined")))
        self.language_combo.blockSignals(True)
        self.language_combo.setCurrentText(self._language_name())
        self.language_combo.blockSignals(False)
        self.chk_bcs_interface.blockSignals(True)
        self.chk_bcs_interface.setChecked(bool(d.get("bcs_interface", False)))
        self.chk_bcs_interface.setEnabled(self._is_bcs())
        self.chk_bcs_interface.blockSignals(False)
        self.os_guide.setCurrentText(str(d.get("os_guide", "Automatic")))
        self.chk_large.setChecked(bool(d.get("large_text")))
        self.chk_contrast.setChecked(bool(d.get("high_contrast")))
        self.chk_quiet.setChecked(bool(d.get("low_stimulation")))
        self.chk_dyslexic.setChecked(bool(d.get("dyslexic_font", False)))
        self.chk_motion.setChecked(bool(d.get("reduce_motion", False)))
        self.chk_dry_run.setChecked(bool(d.get("dry_run", False)))
        self.chk_top.setChecked(bool(d.get("always_on_top", False)))
        self.chk_hotkeys.setChecked(bool(d.get("global_shortcuts", True)))
        self.gaze_port_edit.setText(str(d.get("gaze_port", 8777)))
        self.chk_gaze_token.setChecked(bool(d.get("gaze_require_token", True)))

        self.rate_slider.setValue(int(d.get("speech_rate", 170)))
        self.dwell_slider.setValue(int(round(float(d.get("dwell_seconds", 1.2)) * 10)))
        self.jitter_slider.setValue(int(d.get("dwell_jitter", 20)))
        self.key_size_slider.setValue(int(d.get("keyboard_font_pt", 26)))
        self.scan_slider.setValue(int(d.get("scan_interval_ms", 1400)))
        self.scan_columns.setCurrentText(str(d.get("scan_columns", 3)))
        self.voice_len_slider.setValue(int(d.get("voice_seconds", 6)))
        self.dwell_gesture_combo.setCurrentText(str(d.get("dwell_gesture", "left click")))
        self.chk_sound.setChecked(bool(d.get("sound_cues", True)))

        index = self.voice_language_combo.findData(str(d.get("voice_language", "auto") or "auto"))
        self.voice_language_combo.setCurrentIndex(index if index >= 0 else 0)
        self.chk_voice_auto_stop.setChecked(bool(d.get("voice_auto_stop", True)))

        self._apply_input_settings()
        self._apply_visual_settings()
        self._sync_guard()
        self._update_safety_status()
        self._apply_language(self._language_name(), announce=False)
        self._refresh_favourites()
        self.path_label.setText(f"Settings file: {self.store.path}")
        self.load_voice_settings()

        self.voice_engine_label.setText("Voice input: " + voice_availability())

        if self.chk_hotkeys.isChecked():
            ok, msg = self.hotkeys.start()
            self.bus.publish("hotkeys.start", {"ok": ok, "msg": msg})

    def _on_input_settings_changed(self) -> None:
        self._apply_input_settings()

    def _on_voice_settings_changed(self) -> None:
        """Keep recognition language and auto-stop in the settings store."""
        language = self.voice_language_combo.currentData() or "auto"
        auto_stop = bool(self.chk_voice_auto_stop.isChecked())
        self.store.data["voice_language"] = str(language)
        self.store.data["voice_auto_stop"] = auto_stop
        if self.recorder is not None:
            self.recorder.auto_stop = auto_stop

    def _apply_input_settings(self) -> None:
        seconds = self.dwell_slider.value() / 10
        jitter = self.jitter_slider.value()
        self.dwell.seconds = max(0.2, seconds)
        self.dwell.jitter_px = max(2.0, float(jitter))
        self.store.data.update(
            {
                "dwell_seconds": seconds,
                "dwell_jitter": jitter,
                "keyboard_font_pt": self.key_size_slider.value(),
                "scan_interval_ms": self.scan_slider.value(),
                "scan_columns": int(self.scan_columns.currentText()),
                "voice_seconds": self.voice_len_slider.value(),
                "dwell_gesture": self._dwell_gesture(),
            }
        )
        self.dwell_label.setText(f"Seconds of stillness before a click: {seconds:.1f}")
        self.jitter_label.setText(f"Hand movement tolerated: {jitter} pixels")
        self.key_size_label.setText(f"Keyboard letter size: {self.key_size_slider.value()} pt")
        self.scan_speed_label.setText(f"Scanning moves every {self.scan_slider.value()} ms")
        self.voice_len_label.setText(f"Recording length: {self.voice_len_slider.value()} seconds")
        if self.keyboard is not None:
            self.keyboard.set_font_pt(self.key_size_slider.value())

    def _on_rate_changed(self, value: int) -> None:
        self.rate_label.setText(f"Voice speed: {value} (higher is faster)")
        self.speech.set_rate(value)
        self.store.data["speech_rate"] = int(value)

    def _on_display_changed(self) -> None:
        self._apply_visual_settings()
        self._sync_guard()
        self._update_safety_status()

    def _on_os_guide_changed(self, value: str) -> None:
        self.store.data["os_guide"] = value
        self._refresh_tools()

    def _sync_guard(self) -> None:
        self.guard.dry_run = self.chk_dry_run.isChecked()
        self.pointer.dry_run = self.guard.dry_run
        if self.keyboard is not None:
            self.keyboard.dry_run = self.guard.dry_run
        self.store.data["dry_run"] = self.guard.dry_run

    # ---------- language ----------
    def _on_language_changed(self, value: str) -> None:
        self._apply_language(value, announce=True)

    def _apply_language(self, value: str, announce: bool = False) -> None:
        """Switch phrases, voice commands, spoken voice and OCR preference together."""
        value = BCS_LABEL if is_bcs(value) else "English"
        self.store.data["language"] = value
        self.store.save()
        if hasattr(self, "chk_bcs_interface"):
            self.chk_bcs_interface.setEnabled(is_bcs(value))
        self._apply_menu_language()
        self._rebuild_phrases()
        self._rebuild_voice_keypad()
        if hasattr(self, "voice_hint"):
            self.voice_hint.setText(
                "Say: \"open <app name>\", \"read this\", \"click\", \"scroll down\", \"tab\", "
                "\"enter\", \"type <words>\", \"keyboard\", \"scan\", \"stop\". "
                "Na bosanskom: \"otvori <program>\", \"citaj\", \"klikni\", \"skrolaj dolje\", "
                "\"tastatura\", \"skeniraj\", \"stani\". "
                "F10 starts listening, or opens the command keypad when no speech engine is "
                "installed, so one switch is always enough. \"Lock\" has to be pressed or said "
                "twice before it runs."
            )
        voice_found = self.speech.set_language(is_bcs(value))
        if hasattr(self, "language_status"):
            if is_bcs(value):
                if voice_found:
                    text = "BCS is on: BCS phrases, voice commands and spoken voice are preferred."
                else:
                    text = (
                        "BCS is on for phrases and voice commands. No BCS system voice was found, "
                        "so speech uses the current voice; install a Bosnian/Croatian/Serbian "
                        "voice in the OS for spoken BCS."
                    )
                self.language_status.setText(text)
            else:
                self.language_status.setText("English phrases and voice commands.")
        if announce:
            self._announce(
                "Bosnian, Croatian and Serbian support is on." if is_bcs(value) else "English is on.",
                cue="done",
            )

    def _rebuild_voice_keypad(self) -> None:
        """Rebuild the on-screen command keypad in the chosen language."""
        layout = getattr(self, "voice_keypad", None)
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for index, (label, phrase) in enumerate(voice_keypad(self._language_name())):
            button = QPushButton(label.replace("&", "&&"))  # a single & is a mnemonic
            button.setObjectName("Tile")
            button.setAccessibleName(label)
            button.clicked.connect(lambda _=False, p=phrase: self.run_voice_phrase(p))
            layout.addWidget(button, index // 3, index % 3)

    def _apply_visual_settings(self) -> None:
        large = self.chk_large.isChecked()
        contrast = self.chk_contrast.isChecked()
        quiet = self.chk_quiet.isChecked()
        top = self.chk_top.isChecked()
        dyslexic = self.chk_dyslexic.isChecked()
        reduce_motion = self.chk_motion.isChecked()
        sound = self.chk_sound.isChecked()

        self.store.data.update(
            {
                "large_text": large,
                "high_contrast": contrast,
                "low_stimulation": quiet,
                "dyslexic_font": dyslexic,
                "reduce_motion": reduce_motion,
                "always_on_top": top,
                "sound_cues": sound,
            }
        )

        size = 13 if large else 11
        family = "OpenDyslexic" if dyslexic else "Segoe UI"
        style = APP_STYLE + f"\nQWidget {{ font-size: {size}pt; font-family: '{family}', 'Segoe UI', Arial; }}\n"
        if large:
            style += (
                "\nQPushButton#Tile, QPushButton#DangerTile { min-height: 152px; }"
                "\nQLabel#TileTitle { font-size: 18pt; }"
                "\nQLabel#TileDetail { font-size: 11.5pt; }"
                "\nQLabel#TileNum { font-size: 10pt; }"
                "\nQPushButton { padding: 13px 15px; }"
                # These carry their own fixed sizes, so "larger text" must lift them too.
                "\nQPushButton#Nav { font-size: 13pt; padding: 13px 14px; }"
                "\nQPushButton#Phrase { font-size: 15pt; }"
                "\nQLabel#Brand { font-size: 24px; }"
                "\nQLabel#Sub { font-size: 11px; }"
                "\nQLabel#SideLabel { font-size: 10px; }"
                "\nQLabel#SideHint { font-size: 10pt; }"
                "\nQLabel#Eyebrow { font-size: 10px; }"
                "\nQLabel#Heading { font-size: 34px; }"
                "\nQLabel#Section { font-size: 17px; }"
                "\nQLabel#Banner { font-size: 15px; }"
                "\nQLabel#Muted { font-size: 14pt; }"
                "\nQLabel#Foot { font-size: 10pt; }"
            )
        if contrast:
            style += (
                "\nQMainWindow, QWidget, QWidget#PageContent { background:#000000; color:#ffffff; }"
                "\nQFrame#Sidebar { background:#000000; }"
                "\nQFrame#SideCard { background:#000000; border-color:#8FD0FF; }"
                "\nQPushButton, QLineEdit, QComboBox, QListWidget, QTextEdit { background:#000000; border: 2px solid #8FD0FF; color:#ffffff; }"
                "\nQPushButton#Tile, QPushButton#DangerTile { background:#000000; border: 2px solid #8FD0FF; }"
                "\nQPushButton#Primary { background:#005A9E; border: 2px solid #8FD0FF; }"
                "\nQLabel#Muted, QLabel#TileDetail, QLabel#Foot, QLabel#SideHint { color:#E6F2FA; }"
                "\nQFrame#Rule { background:#8FD0FF; }"
            )
        if quiet:
            style += "\nQPushButton:hover { background:#1d2b38; border-color:#526575; }"
        self.setStyleSheet(style)

        activity = getattr(self, "activity", None)
        if activity is not None:
            activity.set_animated(not reduce_motion)
        self.feedback.set_enabled(sound)

        # Toggling a window flag recreates the native window, so it must be
        # shown again or the app disappears with no way back (especially on
        # Windows). Use the single-flag form and always restore it.
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, top)
        if self.isVisible():
            self.show()
            if top:
                self.raise_()
                self.activateWindow()

    def save_settings(self) -> None:
        self._sync_guard()
        self._apply_input_settings()
        self._on_voice_settings_changed()
        self._on_camera_setting_changed(save=False)
        self.store.data["profile"] = self.profile_combo.currentText()
        self.store.data["language"] = self.language_combo.currentText()
        self.store.data["bcs_interface"] = self.chk_bcs_interface.isChecked()
        self.store.data["global_shortcuts"] = self.chk_hotkeys.isChecked()
        self.store.data["os_guide"] = self.os_guide.currentText()
        self.store.data["gaze_require_token"] = self.chk_gaze_token.isChecked()
        try:
            self.store.data["gaze_port"] = int(self.gaze_port_edit.text() or 8777)
        except ValueError:
            self.store.data["gaze_port"] = 8777
        self.store.save()
        self.bus.publish("settings.saved", {"path": str(self.store.path)})
        QMessageBox.information(self, "Settings saved", f"Saved on this computer to:\n{self.store.path}")

    def apply_profile(self, name: str) -> None:
        self.store.apply_profile(name)
        d = dict(self.store.data)
        for chk, key in [
            (self.chk_large, "large_text"),
            (self.chk_contrast, "high_contrast"),
            (self.chk_quiet, "low_stimulation"),
            (self.chk_dyslexic, "dyslexic_font"),
            (self.chk_motion, "reduce_motion"),
            (self.chk_dry_run, "dry_run"),
        ]:
            chk.setChecked(bool(d.get(key)))
        self.rate_slider.setValue(int(d.get("speech_rate", 170)))
        self.chk_gaze_token.setChecked(bool(d.get("gaze_require_token", True)))
        self.language_combo.blockSignals(True)
        self.language_combo.setCurrentText(self._language_name())
        self.language_combo.blockSignals(False)
        self._apply_language(self._language_name(), announce=False)
        self._apply_visual_settings()
        self._sync_guard()
        self._update_safety_status()
        self.bus.publish("profile.applied", {"name": name})

    def reset_timings(self) -> None:
        """Put the tuned speeds back to factory values, keeping colours and profile."""
        from sidro.core.profiles import DEFAULTS

        self.dwell_slider.setValue(int(round(float(DEFAULTS["dwell_seconds"]) * 10)))
        self.jitter_slider.setValue(int(DEFAULTS["dwell_jitter"]))
        self.key_size_slider.setValue(int(DEFAULTS["keyboard_font_pt"]))
        self.scan_slider.setValue(int(DEFAULTS["scan_interval_ms"]))
        self.scan_columns.setCurrentText(str(DEFAULTS["scan_columns"]))
        self.voice_len_slider.setValue(int(DEFAULTS["voice_seconds"]))
        self.rate_slider.setValue(int(DEFAULTS["speech_rate"]))
        self.dwell_gesture_combo.setCurrentText(str(DEFAULTS["dwell_gesture"]))
        self._apply_input_settings()
        self.speech.set_rate(int(DEFAULTS["speech_rate"]))
        self.store.save()
        self._announce("Dwell, scanning, keyboard and voice speed are back to defaults.", cue="done")
