"""Speaking text: the clipboard, the app in front, the screen, and stepping through it."""

from __future__ import annotations

import os
import shutil
import tempfile

from typing import List

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from sidro.platforms.base import WindowRef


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

    # ---------- OCR of one window the user picks ----------
    def refresh_ocr_windows(self) -> List[WindowRef]:
        """List the other apps' windows; SIDRO's own can never be chosen."""
        windows: List[WindowRef] = []
        if self.adapter is not None:
            try:
                windows = self.adapter.list_windows()
            except Exception as exc:
                self.bus.publish("windows.error", {"error": str(exc)})
        own = os.getpid()
        self.ocr_windows = [
            w for w in windows if (w.title or "").strip() and int(getattr(w, "pid", 0) or 0) != own
        ]
        combo = getattr(self, "ocr_window_combo", None)
        if combo is not None:
            chosen = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems([w.title for w in self.ocr_windows])
            combo.blockSignals(False)
            if combo.count():
                index = combo.findText(chosen) if chosen else 0
                combo.setCurrentIndex(index if index >= 0 else 0)
        status = getattr(self, "ocr_status", None)
        if status is not None:
            status.setText(
                f"{len(self.ocr_windows)} other windows to choose from."
                if self.ocr_windows
                else "No other window is open. Open the program you want, then refresh this list."
            )
        self.bus.publish("windows.listed", {"count": len(self.ocr_windows)})
        return self.ocr_windows

    def _chosen_ocr_window(self):
        combo = getattr(self, "ocr_window_combo", None)
        index = combo.currentIndex() if combo is not None else -1
        windows = getattr(self, "ocr_windows", [])
        if 0 <= index < len(windows):
            return windows[index]
        return None

    def _grab_window(self, window: WindowRef):
        """Photograph only that window, never the desktop around it."""
        if self.adapter is not None:
            try:
                self.adapter.activate_window(window)  # so an overlap is not photographed instead
            except Exception:
                pass
        QApplication.processEvents()

        screen = QApplication.primaryScreen()
        window_id = int(getattr(window, "window_id", 0) or 0)
        rect = None
        if self.adapter is not None and hasattr(self.adapter, "window_rect"):
            try:
                rect = self.adapter.window_rect(window)
            except Exception:
                rect = None
        # On Windows grabbing by window id returns a blank image, so grab the
        # window's rectangle from the desktop instead (activate it first).
        if rect:
            x, y, width, height = rect
            target = QApplication.screenAt(QPoint(int(x), int(y))) or QApplication.primaryScreen()
            if target is not None:
                scale = float(target.devicePixelRatio() or 1.0)
                pixmap = target.grabWindow(
                    0,
                    int(x / scale),
                    int(y / scale),
                    int(width / scale),
                    int(height / scale),
                )
                if not pixmap.isNull():
                    return pixmap
        if window_id and screen is not None:
            pixmap = screen.grabWindow(window_id)
            if not pixmap.isNull():
                return pixmap
        return None

    def read_screen(self) -> None:
        """Read the window picked in the list with Tesseract, then steer through it."""
        QApplication.setOverrideCursor(Qt.CursorShape.CrossCursor)
        try:
            window = self._chosen_ocr_window()
            if window is None:
                self.refresh_ocr_windows()
                window = self._chosen_ocr_window()
            # A blind user should not have to pick the app by hand: if a
            # window is remembered as the one they were using, use it.
            if window is None and self.adapter is not None:
                front = getattr(self.adapter, "front_window", None)
                if callable(front):
                    try:
                        fw = front()
                    except Exception:
                        fw = None
                    if fw is not None:
                        for w in getattr(self, "ocr_windows", []):
                            if getattr(w, "window_id", 0) == getattr(fw, "window_id", 0) or w.title == getattr(fw, "title", None):
                                window = w
                                combo = getattr(self, "ocr_window_combo", None)
                                if combo is not None:
                                    try:
                                        combo.setCurrentIndex(self.ocr_windows.index(w))
                                    except ValueError:
                                        pass
                                break
            if window is None:
                message = "Pick a window to read first. SIDRO's own window is never read."
                self._clear_reading(message)
                self._speak(message)
                return
            if not getattr(self.adapter, "can_capture_window", False):
                message = (
                    "Reading one window is only wired up on Windows so far, so the old text was cleared."
                )
                self._clear_reading(message)
                self._speak(message)
                return
            from sidro.core.ocr import resolve_tesseract

            tess = resolve_tesseract()
            if tess is None:
                message = (
                    "Reading a window needs Tesseract OCR. It ships with SIDRO; if it is missing, "
                    "install it from the External tools page. The old text was cleared."
                )
                self._clear_reading(message)
                self._speak(message)
                return
            self.banner.setText(f"Reading {window.title}...")
            pixmap = self._grab_window(window)
            if pixmap is None or pixmap.isNull() or pixmap.width() < 8 or pixmap.height() < 8:
                message = f"Nothing was recognised in {window.title}, so the old text was cleared."
                self._clear_reading(message)
                self._speak(message)
                return
            path = ""
            try:
                handle, path = tempfile.mkstemp(prefix="sidro_window_", suffix=".png")
                os.close(handle)
                if not pixmap.save(path, "PNG"):
                    raise RuntimeError("the window could not be photographed")
                from sidro.core.ocr import installed_languages, pick_language, ocr_text

                bcs = False
                try:
                    bcs = bool(self._is_bcs())
                except Exception:
                    pass
                language = pick_language(bcs, installed_languages(tess))
                code, out = ocr_text(path, tess, language, timeout_s=60)
                text = (out or "").strip()
                if code != 0 or not text:
                    raise RuntimeError("nothing in that window could be recognised")
            except Exception as exc:
                message = f"Nothing was recognised in {window.title}, so the old text was cleared. ({exc})"
                self._clear_reading(message)
                self._speak("Nothing was recognised in that window. The old text was cleared.")
                return
            finally:
                if path:
                    try:
                        os.unlink(path)
                    except Exception:
                        pass
            self.read_view.setPlainText(text)
            self._load_reading(text)
            self._speak(f"Here is what is in {window.title}. " + self.reader.current_sentence())
            self._goto("read", announce=False)  # the text starts speaking; do not talk over it
            self.bus.publish("window.read", {"chars": len(text), "window": window.title})
        finally:
            QApplication.restoreOverrideCursor()

    def _update_reader_message(self, message: str) -> None:
        label = getattr(self, "read_position", None)
        if label is not None:
            label.setText(message)

    def stop_speech(self) -> None:
        self.speech.stop()
        self.bus.publish("speech.stopped", {})

    def test_speech(self) -> None:
        self._speak("Sidro voice test. Text to speech is working on this computer.")
