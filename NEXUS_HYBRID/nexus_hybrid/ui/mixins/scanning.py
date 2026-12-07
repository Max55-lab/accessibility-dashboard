"""Single-switch scanning and the one table of app actions."""

from __future__ import annotations

from typing import List

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMessageBox

from nexus_hybrid.core.launch import SYSTEM_ACTIONS
from nexus_hybrid.ui.scan_overlay import ScanAction, ScanOverlay


class ScanningMixin:
    """Single-switch scanning and the one table of app actions."""
    def _actions(self):
        """The one table of what this app can do, shared by the scan grid and dispatch."""
        actions = [
            ("read_clipboard", "Read what I copied", "Speaks the clipboard", self.read_clipboard),
            ("keyboard", "Big keyboard", "Type with big keys", self.open_keyboard),
            ("keys", "Navigation keys", "Tab, Enter, arrows", self.open_key_bar),
            ("voice", "Voice command", "Press and speak", self.start_voice),
            ("phrases", "Phrase board", "Type a whole sentence with one press", lambda: self._goto("input")),
            ("dwell", "Click for me", "Turn hover-to-click on or off", self.toggle_dwell),
            ("apps", "Apps & windows", "Open a program", lambda: self._goto("apps")),
            ("app_controls", "Read the app in front", "Hear its buttons", self.read_front_app),
            ("stop", "Stop everything", "Turns all helpers off", self.stop_everything),
            ("help", "Tutorial", "Opens the help page", lambda: self._goto("help")),
        ]
        for system in SYSTEM_ACTIONS:
            actions.append(
                (system.key, system.label, system.hint, lambda key=system.key: self._run_system(key))
            )
        return actions

    def _scan_actions(self) -> List[ScanAction]:
        return [ScanAction(key, label, hint) for key, label, hint, _handler in self._actions()]

    def start_scanning(self) -> None:
        if self.scan is not None and self.scan.isVisible():
            self.scan.raise_()
            return
        self.scan = ScanOverlay(self._scan_actions(), self)
        self.scan.chosen.connect(self._on_scan_chosen)
        self.scan.cancelled.connect(self._on_scan_closed)
        self.scan.start(interval_ms=self.scan_slider.value(), columns=int(self.scan_columns.currentText()))
        self.bus.publish("scan.started", {"interval_ms": self.scan_slider.value()})
        self._update_banner()

    def _on_scan_chosen(self, key: str) -> None:
        self.scan = None
        label = next((name for code, name, _hint, _fn in self._actions() if code == key), key)
        self.bus.publish("scan.chosen", {"key": key})
        self._update_banner()
        self._announce(f"Chosen: {label}.", cue="choose")
        QTimer.singleShot(120, lambda: self._dispatch(key))

    def _on_scan_closed(self) -> None:
        self.scan = None
        self.bus.publish("scan.cancelled", {})
        self._update_banner()

    def _dispatch(self, key: str) -> None:
        if key != "dwell" and self.guard.locked:
            QMessageBox.warning(self, "Panic lock", "The panic lock is on.")
            return
        for action_key, _label, _hint, handler in self._actions():
            if action_key == key:
                handler()
                return

    def _run_system(self, key: str) -> None:
        action = next((a for a in SYSTEM_ACTIONS if a.key == key), None)
        if action is None:
            return
        ok, msg = action.run()
        self.bus.publish("app.launched", {"app": key, "ok": ok, "msg": msg})
        if not ok:
            QMessageBox.warning(self, "Could not open", msg)
