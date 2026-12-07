"""Panic lock, stop-everything, global keys and the credits panel."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidgetItem, QMessageBox


class SafetyMixin:
    """Panic lock, stop-everything, global keys and the credits panel."""
    def toggle_lock(self) -> None:
        self.guard.locked = not self.guard.locked
        if self.guard.locked:
            if self.dwell_on:
                self.stop_dwell()
            if self.scan is not None:
                self.scan.stop()
                self.scan = None
        self.bus.publish("safety.lock", {"locked": self.guard.locked})
        self._update_safety_status()

    def _clear_log(self) -> None:
        self.log_view.clear()

    def stop_everything(self) -> None:
        if self.dwell_on:
            self.stop_dwell()
        if self.keyboard is not None:
            self.keyboard.close()
        if self.key_bar is not None:
            self.key_bar.close()
        if self.scan is not None:
            self.scan.stop()
            self.scan = None
        if self.gaze.running:
            self.gaze.stop()
            self._set_gaze_running(False, "Gaze bridge stopped.")
        self.speech.stop()
        self.bus.publish("all.stopped", {})
        self._update_banner()

    def _on_hotkey(self, name: str) -> None:
        if name == "stop_all":
            self.stop_everything()
        elif name == "read_clipboard":
            self.read_clipboard()
        elif name == "scan":
            self.start_scanning()
        elif name == "keyboard":
            self.open_keyboard()
        elif name == "voice":
            self.start_voice()

    def _on_hotkeys_toggled(self) -> None:
        enabled = self.chk_hotkeys.isChecked()
        self.store.data["global_shortcuts"] = enabled
        if enabled:
            ok, msg = self.hotkeys.start()
            self.bus.publish("hotkeys.start", {"ok": ok, "msg": msg})
            if not ok:
                QMessageBox.warning(self, "Global keys unavailable", msg)
        else:
            self.hotkeys.stop()
            self.bus.publish("hotkeys.stop", {})
        self._update_banner()

    def _show_credit(self, current: Optional[QListWidgetItem], _previous=None) -> None:
        if current is None:
            return
        c = current.data(Qt.ItemDataRole.UserRole) or {}
        self.credit_detail.setPlainText(
            f"Name: {c.get('name', '')}\n"
            f"URL: {c.get('url', '')}\n"
            f"Release/tag: {c.get('release', '')}\n"
            f"Platforms: {c.get('platforms', '')}\n\n"
            f"Use in NEXUS HYBRID:\n{c.get('use', '')}\n\n"
            "Permission note: user stated owners were contacted and permission was granted to use/reference the project."
        )
