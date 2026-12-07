"""Settings, profiles and the visual theme."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox

from nexus_hybrid.core.voice import voice_availability
from nexus_hybrid.ui.widgets import APP_STYLE


class SettingsMixin:
    """Settings, profiles and the visual theme."""
    def _load_settings(self) -> None:
        d = dict(self.store.data)
        self.profile_combo.setCurrentText(str(d.get("profile", "Custom / combined")))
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

        self.rate_slider.setValue(int(d.get("speech_rate", 170)))
        self.dwell_slider.setValue(int(round(float(d.get("dwell_seconds", 1.2)) * 10)))
        self.jitter_slider.setValue(int(d.get("dwell_jitter", 20)))
        self.key_size_slider.setValue(int(d.get("keyboard_font_pt", 26)))
        self.scan_slider.setValue(int(d.get("scan_interval_ms", 1400)))
        self.scan_columns.setCurrentText(str(d.get("scan_columns", 3)))
        self.voice_len_slider.setValue(int(d.get("voice_seconds", 6)))
        self.dwell_gesture_combo.setCurrentText(str(d.get("dwell_gesture", "left click")))
        self.chk_sound.setChecked(bool(d.get("sound_cues", True)))

        self._apply_input_settings()
        self._apply_visual_settings()
        self._sync_guard()
        self._update_safety_status()
        self._rebuild_phrases()
        self._refresh_favourites()
        self.path_label.setText(f"Settings file: {self.store.path}")

        self.voice_engine_label.setText("Voice input: " + voice_availability())

        if self.chk_hotkeys.isChecked():
            ok, msg = self.hotkeys.start()
            self.bus.publish("hotkeys.start", {"ok": ok, "msg": msg})

    def _on_input_settings_changed(self) -> None:
        self._apply_input_settings()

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
                "\nQPushButton#Tile { min-height: 108px; }"
                "\nQLabel#TileTitle { font-size: 18pt; }"
                "\nQLabel#TileDetail { font-size: 11.5pt; }"
                "\nQPushButton { padding: 13px 15px; }"
                # These carry their own fixed sizes, so "larger text" must lift them too.
                "\nQPushButton#Nav { font-size: 14pt; padding: 13px 16px; }"
                "\nQPushButton#Phrase { font-size: 15pt; }"
                "\nQLabel#Brand { font-size: 24px; }"
                "\nQLabel#Sub { font-size: 11px; }"
                "\nQLabel#SideLabel { font-size: 11px; }"
                "\nQLabel#Heading { font-size: 32px; }"
                "\nQLabel#Section { font-size: 17px; }"
                "\nQLabel#Banner { font-size: 15px; }"
                "\nQLabel#Muted { font-size: 14pt; }"
            )
        if contrast:
            style += (
                "\nQMainWindow, QWidget { background:#000000; color:#ffffff; }"
                "\nQPushButton { background:#000000; border: 2px solid #8fd3ff; }"
                "\nQFrame#Sidebar { background:#000000; }"
            )
        if quiet:
            style += "\nQPushButton:hover { background:#1d2b38; border-color:#526575; }"
        self.setStyleSheet(style)

        self.activity.set_animated(not reduce_motion)
        self.feedback.set_enabled(sound)

        flags = self.windowFlags()
        if top:
            self.setWindowFlags(flags | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(flags & ~Qt.WindowType.WindowStaysOnTopHint)
        if self.isVisible():
            self.show()

    def save_settings(self) -> None:
        self._sync_guard()
        self._apply_input_settings()
        self.store.data["profile"] = self.profile_combo.currentText()
        self.store.data["global_shortcuts"] = self.chk_hotkeys.isChecked()
        self.store.data["os_guide"] = self.os_guide.currentText()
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
            (self.chk_dry_run, "dry_run"),
        ]:
            chk.setChecked(bool(d.get(key)))
        self.rate_slider.setValue(int(d.get("speech_rate", 170)))
        self._apply_visual_settings()
        self._sync_guard()
        self._update_safety_status()
        self.bus.publish("profile.applied", {"name": name})

    def reset_timings(self) -> None:
        """Put the tuned speeds back to factory values, keeping colours and profile."""
        from nexus_hybrid.core.profiles import DEFAULTS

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
