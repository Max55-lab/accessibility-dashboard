"""Single-switch scanning and the one table of app actions."""

from __future__ import annotations

import time
from typing import List, Optional, Sequence

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMessageBox

from nexus_hybrid.core.launch import SYSTEM_ACTIONS
from nexus_hybrid.platforms.base import AccessibleControl, WindowRef
from nexus_hybrid.ui.scan_overlay import ScanAction, ScanOverlay

# Control types a switch user can actually do something with. Anything else
# (panes, groups, plain text) would only make the grid longer.
ACTION_ROLES = frozenset(
    {
        "Button",
        "SplitButton",
        "MenuItem",
        "CheckBox",
        "RadioButton",
        "ComboBox",
        "ListItem",
        "TabItem",
        "Hyperlink",
        "TreeItem",
        "Edit",
        "Document",
        "Spinner",
        "Slider",
    }
)

# How many of another app's controls one scan pass offers.
CONTROL_LIMIT = 48


def control_scan_actions(
    controls: Sequence[AccessibleControl], limit: int = CONTROL_LIMIT
) -> List[ScanAction]:
    """Turn another app's controls into scan tiles ("ctl:<index>" keys)."""
    actions: List[ScanAction] = []
    for index, control in enumerate(list(controls)[: max(0, int(limit))]):
        label = " ".join(str(control.label or "").split())
        if len(label) > 44:
            label = label[:43].rstrip() + "..."
        actions.append(ScanAction(f"ctl:{index}", label or control.role, control.role))
    return actions


class ScanningMixin:
    """Single-switch scanning and the one table of app actions."""

    def _init_front_tracking(self) -> None:
        """Follow the last app used, so a later scan can aim at it."""
        remember = getattr(self.adapter, "remember_foreground", None)
        if not callable(remember):
            return
        remember()
        timer = QTimer(self)
        timer.setInterval(800)
        timer.timeout.connect(remember)
        timer.start()
        self.front_timer = timer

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
            ("app_scan", "Scan the app in front", "Press its own buttons", self.scan_front_app),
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

    def _show_scan(
        self, actions: List[ScanAction], heading: str = "", title: str = "One-key scanning"
    ) -> None:
        if self.scan is not None:
            self.scan.stop()
        overlay = ScanOverlay(actions, self, heading=heading, title=title)
        overlay.chosen.connect(self._on_scan_chosen)
        overlay.cancelled.connect(self._on_scan_closed)
        self.scan = overlay
        overlay.start(interval_ms=self.scan_slider.value(), columns=int(self.scan_columns.currentText()))
        self._update_banner()

    def start_scanning(self) -> None:
        if self.scan is not None:
            if self.scan.isVisible():
                self.scan.raise_()
                return
            self.scan.stop()
            self.scan = None
        if self.command_scan is not None:
            # One full-screen grid at a time, whichever key opened it.
            self.command_scan.stop()
            self.command_scan = None
        self._show_scan(self._scan_actions())
        self.bus.publish("scan.started", {"interval_ms": self.scan_slider.value()})

    def scan_front_app(self) -> None:
        """Scan the buttons of the app you were last in - Word, a browser, anything.

        The controls are read before the grid opens, so the grid can take the
        focus without losing the target; a press goes through the accessibility
        API, not the mouse.
        """
        if self.guard.locked:
            QMessageBox.warning(self, "Panic lock", "The panic lock is on.")
            return
        adapter = self.adapter
        if adapter is None or not getattr(adapter, "scans_front_controls", False):
            message = "Pressing another app's buttons needs the Windows accessibility adapter."
            self._announce(message, cue="error")
            return
        window = adapter.front_window()
        if window is None:
            self._announce(
                "I have not seen another app yet. Open the program you want, then scan again.",
                cue="error",
            )
            return
        ok, message = adapter.availability()
        if not ok:
            self._announce(message, cue="error")
            QMessageBox.warning(self, "Setup needed", message)
            return
        try:
            usable = self._pressable_controls(adapter, window)
        except Exception as exc:
            self._announce(f"I could not list the buttons in {window.title}. {exc}", cue="error")
            return
        if len(usable) <= 6:
            # Chromium-based apps build their accessibility tree on the first ask:
            # the first read can be window chrome only, the second one the real page.
            time.sleep(0.25)
            try:
                retry = self._pressable_controls(adapter, window)
            except Exception:
                retry = []
            if len(retry) > len(usable):
                usable = retry
        if not usable:
            self._announce(f"{window.title} exposes no buttons I can press.", cue="error")
            return
        self._scan_controls = usable
        self._scan_window = window
        actions = control_scan_actions(usable)
        actions.append(ScanAction("nexus_scan", "NEXUS commands", "Back to these choices"))
        self._show_scan(
            actions,
            f"{window.title}: Space / Enter = press    Arrows = move    Esc = cancel",
            title=f"Pressing buttons in {window.title}",
        )
        shown = len(actions) - 1
        more = "" if shown >= len(usable) else f" Showing the first {shown}."
        self._announce(
            f"{len(usable)} controls in {window.title}.{more} Space presses the highlighted one.",
            cue="done",
        )
        self.bus.publish("controls.scan", {"window": window.title, "count": len(usable)})

    @staticmethod
    def _pressable_controls(adapter, window) -> List[AccessibleControl]:
        """The controls of that window a switch user can actually press."""
        return [c for c in adapter.get_controls(window) if c.enabled and c.role in ACTION_ROLES]

    def _on_scan_chosen(self, key: str) -> None:
        if key.startswith("ctl:"):
            self._press_scanned_control(key)
            return
        self.scan = None
        self._scan_controls = []
        self._scan_window = None
        self.bus.publish("scan.chosen", {"key": key})
        self._update_banner()
        if key == "nexus_scan":
            QTimer.singleShot(120, self.start_scanning)
            return
        label = next((name for code, name, _hint, _fn in self._actions() if code == key), key)
        self._announce(f"Chosen: {label}.", cue="choose")
        QTimer.singleShot(120, lambda: self._dispatch(key))

    def _press_scanned_control(self, key: str) -> None:
        """Press one of another app's controls, once the grid is out of the way."""
        controls, window = self._scan_controls, self._scan_window
        self._scan_controls = []
        self._scan_window = None
        self.scan = None
        self._update_banner()
        try:
            control = controls[int(key.split(":", 1)[1])]
        except (ValueError, IndexError):
            return
        QTimer.singleShot(140, lambda: self._activate_scanned(control, window))

    def _activate_scanned(self, control: AccessibleControl, window: Optional[WindowRef]) -> None:
        adapter = self.adapter
        if adapter is None:
            return
        title = window.title if window is not None else "the app"
        try:
            if window is not None:
                try:
                    adapter.activate_window(window)  # the press should land where you can see it
                except Exception:
                    pass
            adapter.activate(control)
        except Exception as exc:
            message = f"Could not press {control.label} in {title}. {exc}"
            self._update_banner()
            self._announce(message, cue="error")
            self.bus.publish("controls.failed", {"label": control.label, "error": str(exc)})
            return
        self._update_banner()
        self._announce(f"Pressed {control.label}.", cue="click")
        self.bus.publish("controls.pressed", {"label": control.label, "window": title})

    def _on_scan_closed(self) -> None:
        self.scan = None
        self._scan_controls = []
        self._scan_window = None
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
