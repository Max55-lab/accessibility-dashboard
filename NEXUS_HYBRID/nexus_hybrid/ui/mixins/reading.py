"""Speaking text: the clipboard, the app in front, the screen, and stepping through it."""

from __future__ import annotations

import os
import shutil
import tempfile

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication, QMessageBox


class ReadingMixin:
    """Read aloud, with the reader able to go back, repeat or skip ahead."""

    def _speak(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        try:
            self.speech.speak(text)
            self.bus.publish("speech.speak", {"chars": len(text)})
        except Exception as exc:
            self.bus.publish("speech.error", {"error": str(exc)})
            QMessageBox.warning(self, "Voice unavailable", str(exc))

    # ---------- the reader the user steers ----------
    def _load_reading(self, text: str) -> None:
        self.reader.load(text)
        self._update_reader_status()

    def _update_reader_status(self) -> None:
        label = getattr(self, "read_position", None)
        if label is not None:
            label.setText(self.reader.position())

    def _speak_reader(self, sentence: str) -> None:
        if not sentence:
            self._speak("There is nothing loaded. Read something first.")
            return
        self._speak(sentence)
        self._update_reader_status()
        self._cue("click")

    def read_next_sentence(self) -> None:
        self._speak_reader(self.reader.next_sentence())

    def read_previous_sentence(self) -> None:
        self._speak_reader(self.reader.previous_sentence())

    def read_current_sentence(self) -> None:
        self._speak_reader(self.reader.current_sentence())

    # ---------- sources ----------
    def read_clipboard(self) -> None:
        text = (QApplication.clipboard().text() or "").strip()
        if not text:
            QMessageBox.information(self, "Nothing copied", "Copy some text first (Ctrl+C in any app), then press again.")
            return
        self.read_view.setPlainText(text[:8000])
        self._load_reading(text)
        self._speak(text)
        self._goto("read", announce=False)  # the text starts speaking; do not talk over it

    def read_front_app(self) -> None:
        self.banner.setText("Switch to the app you want me to read... reading in 3 seconds.")
        QTimer.singleShot(3000, self._read_front_app_now)

    def _read_front_app_now(self) -> None:
        self._update_banner()
        if self.adapter is None:
            QMessageBox.warning(self, "Not supported", "Reading other apps is not available on this system.")
            return
        ok, msg = self.adapter.availability()
        if not ok:
            QMessageBox.warning(self, "Setup needed", msg)
            return
        try:
            controls = self.adapter.get_controls()
        except Exception as exc:
            self.bus.publish("controls.error", {"error": str(exc)})
            QMessageBox.warning(self, "Could not read that app", str(exc))
            return
        if not controls:
            self._speak("I found no accessible controls in the app in front.")
            return
        listing = "\n".join(f"[{c.role}] {c.label}" for c in controls[:80])
        self.read_view.setPlainText(listing)
        self._load_reading(listing)
        spoken = ", ".join(f"{c.role} {c.label}" for c in controls[:20])
        self._speak(f"{len(controls)} controls. {spoken}")
        self.bus.publish("controls.read", {"count": len(controls)})

    def _clear_reading(self, message: str) -> None:
        """Drop old text so a failed scan is never read aloud as if it were the screen."""
        self.read_view.setPlainText("")
        self.reader.load("")
        self._update_reader_status()
        self._update_reader_message(message)

    def read_screen(self) -> None:
        """Read the screen in front with Tesseract, then steer through the text."""
        if shutil.which("tesseract") is None:
            message = (
                "Reading the screen needs Tesseract OCR. Install it from the External tools page. "
                "The old text was cleared."
            )
            self._clear_reading(message)
            self._speak(message)
            return
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            self._speak("I could not find a screen to read.")
            return
        path = ""
        try:
            handle, path = tempfile.mkstemp(prefix="nexus_screen_", suffix=".png")
            os.close(handle)
            pixmap = screen.grabWindow(0)
            if pixmap.isNull() or not pixmap.save(path, "PNG"):
                raise RuntimeError("the screen could not be captured")
            from nexus_hybrid.core.integrations import run_command

            code, out = run_command(["tesseract", path, "stdout"], timeout_s=60)
            text = (out or "").strip()
            if code != 0 or not text:
                raise RuntimeError("nothing on this screen could be recognised")
        except Exception as exc:
            message = f"Nothing was recognised on the screen, so the old text was cleared. ({exc})"
            self._clear_reading(message)
            self._speak("Nothing was recognised on the screen. The old text was cleared.")
            return
        finally:
            if path:
                try:
                    os.unlink(path)
                except Exception:
                    pass
        self.read_view.setPlainText(text)
        self._load_reading(text)
        self._speak("Here is what is on the screen. " + self.reader.current_sentence())
        self._goto("read", announce=False)  # the text starts speaking; do not talk over it
        self.bus.publish("screen.read", {"chars": len(text)})

    def _update_reader_message(self, message: str) -> None:
        label = getattr(self, "read_position", None)
        if label is not None:
            label.setText(message)

    def stop_speech(self) -> None:
        self.speech.stop()
        self.bus.publish("speech.stopped", {})

    def test_speech(self) -> None:
        self._speak("Nexus hybrid voice test. Text to speech is working on this computer.")
