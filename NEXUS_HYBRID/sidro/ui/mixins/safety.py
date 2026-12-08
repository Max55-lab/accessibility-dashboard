"""Panic lock, stop-everything, the action journal and the credits panel."""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidgetItem, QMessageBox


class SafetyMixin:
    """Panic lock, stop-everything, the action journal and the credits panel."""

    def record_action(
        self,
        label: str,
        detail: str = "",
        undo: Optional[Callable[[], Tuple[bool, str]]] = None,
    ) -> None:
        """Put one helper action in the visible journal (safe to call anywhere)."""

        self.guard.record(label, detail, undo)
        self._refresh_last_action()

    def undo_last_action(self) -> None:
        record, message = self.guard.undo_last()
        self._refresh_last_action()
        if record is None:
            self._announce(message, cue="error")
            return
        self._announce(message, cue="done")
        self.bus.publish(
            "action.undone",
            {"label": record.label, "detail": record.detail, "message": message},
        )

    def _refresh_last_action(self) -> None:
        label = getattr(self, "last_action_label", None)
        button = getattr(self, "undo_btn", None)
        if label is None or button is None:
            return
        last = self.guard.last()
        label.setText("Last action: " + (last.describe() if last is not None else "none yet"))
        button.setEnabled(self.guard.last_undoable() is not None)

    def toggle_lock(self) -> None:
        self.guard.locked = not self.guard.locked
        if self.guard.locked:
            if self.dwell_on:
                self.stop_dwell()
            if self.scan is not None:
                self.scan.stop()
                self.scan = None
            if self.keyboard is not None:
                self.keyboard.close()
            if self.key_bar is not None:
                self.key_bar.close()
        self.bus.publish("safety.lock", {"locked": self.guard.locked})
        self._update_safety_status()
        self._refresh_last_action()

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
        if self.command_scan is not None:
            self.command_scan.close()
            self.command_scan = None
        if self.gaze.running:
            self.gaze.stop()
            self._set_gaze_running(False, "Gaze bridge stopped.")
        # Stopping everything must stop the camera too: it is the one helper
        # that keeps moving the pointer on its own.
        if self.camera_tracker.running:
            if getattr(self, "_camera_status_timer", None) is not None:
                self._camera_status_timer.stop()
                self._camera_status_timer = None
            self.camera_tracker.stop()
            self._clear_camera_preview()
            self._stop_camera_dwell()
            self._set_camera_running(False, "Camera tracker stopped.")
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
            f"Use in SIDRO:\n{c.get('use', '')}\n\n"
            "Permission note: user stated owners were contacted and permission was granted to use/reference the project."
        )
