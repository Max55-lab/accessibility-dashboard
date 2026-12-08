"""Spoken guidance for blind users and anyone who cannot look at the screen.

The app used to announce only to a screen reader and then stay silent for
everyone else: a blind person had to open the window and explore it visually
before knowing what to press. This mixin makes the interface speak for itself:
on startup, when a page changes, when a control receives keyboard focus, when
a message box opens, and on demand with F1 / F2.
"""

from __future__ import annotations

from typing import List

from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

PAGE_GUIDE = {
    "start": "Start here. Big tiles turn each helper on. F9 stops everything.",
    "input": (
        "Hands-free input. Click for me, the big keyboard, one-key scanning, "
        "the phrase board, voice commands and the camera head tracker."
    ),
    "apps": "Apps and windows. Read or open an installed program, or switch to a window.",
    "web": "Web and browsing. Type an address, search, or open a saved site.",
    "read": "Read aloud. Speaks copied text, the app in front, or one window with OCR.",
    "display": (
        "Display and comfort. Profiles, large text, high contrast, calming colours, "
        "spoken interface and starting with the computer."
    ),
    "tools": "External tools. Shows which optional helpers are installed.",
    "help": "Tutorial and help. The walkthrough, safety lock, self-test and credits.",
}


def _widget_label(widget: QWidget) -> str:
    """The most useful short name a control offers to speech."""
    name = (widget.accessibleName() or "").strip()
    if name:
        return name
    if isinstance(widget, QComboBox):
        return (widget.currentText() or "").strip()
    if isinstance(widget, (QPushButton, QCheckBox)):
        return " ".join((widget.text() or "").split())
    if isinstance(widget, QLineEdit):
        return (widget.placeholderText() or "").strip()
    return ""


class SpeechEventFilter(QObject):
    """Speak keyboard focus and message boxes when self-voice is on."""

    def __init__(self, win) -> None:
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, event):  # noqa: N802 (Qt name)
        try:
            if event.type() == QEvent.Type.FocusIn and isinstance(obj, QWidget):
                if self.win._should_speak_focus():
                    label = _widget_label(obj)
                    if label:
                        QTimer.singleShot(0, lambda text=label: self.win.announcer.announce(text))
            elif event.type() == QEvent.Type.Show and isinstance(obj, QMessageBox):
                if self.win._should_speak_focus() and not getattr(obj, "_sidro_announced", False):
                    parts = [
                        obj.windowTitle(),
                        obj.text(),
                        obj.informativeText(),
                        obj.detailedText(),
                    ]
                    message = ". ".join(part.strip() for part in parts if part and part.strip())
                    if message:
                        QTimer.singleShot(
                            0, lambda text=message: self.win.announcer.announce(text)
                        )
        except Exception:
            pass
        return False


class GuideMixin:
    """Spoken welcome, spoken help, page descriptions and focus speech."""

    def _should_speak_focus(self) -> bool:
        return bool(
            getattr(self, "announcer", None)
            and self.announcer.will_speak
            and self.store.data.get("speak_focus", True)
        )

    def install_focus_speaker(self) -> None:
        if getattr(self, "_speech_filter", None) is not None:
            return
        self._speech_filter = SpeechEventFilter(self)
        app = getattr(self, "qapp", None)
        if app is not None:
            app.installEventFilter(self._speech_filter)

    def set_self_voice(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.self_voice = enabled
        self.announcer.enabled = enabled
        self.store.data["self_voice"] = enabled
        if enabled:
            self._announce(
                "The interface will now speak. Press F1 at any time for spoken help."
            )
        else:
            # Say it before going quiet, so the person knows the change worked.
            self.announcer.announce("Interface speech is off.")

    def _on_speak_focus_toggled(self) -> None:
        self.store.data["speak_focus"] = bool(self.chk_speak_focus.isChecked())

    def _on_self_voice_toggled(self) -> None:
        self.set_self_voice(self.chk_self_voice.isChecked())

    def _on_autostart_toggled(self) -> None:
        from sidro.core import autostart

        wanted = bool(self.chk_autostart.isChecked())
        ok, msg = autostart.set_enabled(wanted)
        if not ok:
            # Put the switch back so it never lies about the real state.
            self.chk_autostart.blockSignals(True)
            self.chk_autostart.setChecked(autostart.is_enabled())
            self.chk_autostart.blockSignals(False)
        self.store.data["autostart"] = bool(self.chk_autostart.isChecked())
        self._announce(msg)

    def _on_tray_toggled(self) -> None:
        wanted = bool(self.chk_tray.isChecked())
        self.store.data["minimize_to_tray"] = wanted
        if wanted and self.tray is None:
            self._announce(
                "This computer has no notification area, so the window will close normally."
            )
            self.chk_tray.blockSignals(True)
            self.chk_tray.setChecked(False)
            self.chk_tray.blockSignals(False)
            self.store.data["minimize_to_tray"] = False

    def load_voice_settings(self) -> None:
        """Show the saved spoken-interface choices without firing their handlers."""
        d = dict(self.store.data)
        for widget, key in (
            (getattr(self, "chk_self_voice", None), "self_voice"),
            (getattr(self, "chk_speak_focus", None), "speak_focus"),
            (getattr(self, "chk_autostart", None), "autostart"),
            (getattr(self, "chk_tray", None), "minimize_to_tray"),
        ):
            if widget is None:
                continue
            widget.blockSignals(True)
            widget.setChecked(bool(d.get(key, widget.isChecked())))
            widget.blockSignals(False)
        self.self_voice = bool(d.get("self_voice", True))
        self.announcer.enabled = self.self_voice
        label = getattr(self, "voice_route_label", None)
        if label is not None:
            route = self.announcer.screen_reader
            if route:
                label.setText(
                    f"Screen reader detected: {route}. SIDRO will speak through it so you "
                    "never hear two voices."
                )
            elif self.self_voice:
                label.setText("No screen reader detected. The built-in voice will speak the interface.")
            else:
                label.setText("Interface speech is off. Turn it on to hear pages and controls.")

    def speak_welcome(self) -> None:
        if not self.self_voice and not getattr(self.announcer, "using_screen_reader", False):
            return
        self._announce(
            "SIDRO is ready. "
            "Press F1 for spoken help. F2 reads the controls on this page. "
            "F6 reads copied text, F7 starts one-key scanning, F8 opens the big keyboard, "
            "F9 stops everything, and F10 starts a voice command."
        )
        self._announce(PAGE_GUIDE.get(self._current_page(), ""))

    def speak_help(self) -> None:
        self._announce(
            "SIDRO help. "
            "F1 speaks this help. F2 reads the controls on the page you are on. "
            "F6 reads text you copied. F7 opens one-key scanning. F8 opens the big keyboard. "
            "F9 stops every helper. F10 starts voice command, or opens the command keypad "
            "when no speech engine is installed. "
            "Click for me turns a steady hover into a click. "
            "The camera head tracker moves the pointer with your head; if it moves the wrong "
            "way, tick Mirror camera horizontally on the Hands-free input page. "
            "Display and comfort has the spoken interface switch, and Start with Windows."
        )

    def speak_this_page(self) -> None:
        page_key = self._current_page()
        label = next(
            (name for key, name, _build in self._page_builders() if key == page_key),
            page_key,
        )
        self._announce(f"{label}. {PAGE_GUIDE.get(page_key, '')}")
        controls = self._page_control_names()
        if controls:
            self._announce("On this page: " + ", ".join(controls[:14]) + ".")

    def _current_page(self) -> str:
        try:
            from sidro.ui.pages import PAGE_BUILDERS

            key = PAGE_BUILDERS[self.pages.currentIndex()][0]
            return key
        except Exception:
            return "start"

    @staticmethod
    def _page_builders():
        from sidro.ui.pages import PAGE_BUILDERS

        return PAGE_BUILDERS

    def _page_control_names(self) -> List[str]:
        page = self.pages.currentWidget()
        if page is None:
            return []
        names: List[str] = []
        seen = set()
        for widget in page.findChildren(QWidget):
            if not widget.isVisibleTo(page):
                continue
            label = _widget_label(widget)
            if not label or label in seen:
                continue
            seen.add(label)
            names.append(label)
        return names

    def read_tutorial_aloud(self) -> None:
        text = getattr(self, "help_text", None)
        if text is None:
            return
        self._load_reading(text.toPlainText())
        self.read_view.setPlainText(text.toPlainText())
        self._goto("read", announce=False)
        self._speak_reader(self.reader.current_sentence())

    def _notify(self, title: str, message: str, warning: bool = False) -> None:
        """A message box that also speaks, for people who cannot see it."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning if warning else QMessageBox.Icon.Information)
        box.setWindowTitle(title)
        box.setText(message)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box._sidro_announced = True  # type: ignore[attr-defined]
        if self._should_speak_focus():
            self._announce(f"{title}. {message}")
        box.exec()
