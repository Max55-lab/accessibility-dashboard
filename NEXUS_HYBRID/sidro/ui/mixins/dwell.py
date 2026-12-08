"""Hover-to-click: the dwell engine, its gesture, pointer tracking and the ring."""

from __future__ import annotations

import time

from PyQt6.QtWidgets import QApplication, QMessageBox

from sidro.ui.widgets import restyle


class DwellMixin:
    """Hover-to-click: the dwell engine, its gesture, pointer tracking and the ring."""

    def _update_dwell_ui(self) -> None:
        if self.dwell_on:
            self.dwell_btn.setText("Click for me is ON - press to stop")
            self.dwell_btn.setObjectName("Primary")
        else:
            self.dwell_btn.setText("Turn click for me ON")
            self.dwell_btn.setObjectName("")
        restyle(self.dwell_btn)
        self._update_banner()

    def toggle_dwell(self) -> None:
        if self.guard.locked:
            QMessageBox.warning(self, "Panic lock", "The panic lock is on. Turn it off in Tutorial & help first.")
            return
        if self.dwell_on:
            self.stop_dwell()
        else:
            self.start_dwell()

    def start_dwell(self) -> None:
        ok, msg = self.pointer.start()
        if not ok:
            self.bus.publish("dwell.error", {"error": msg})
            QMessageBox.warning(
                self,
                "Click for me cannot start",
                f"{msg}\n\nIf the helper package is missing, run:\n"
                ".venv\\Scripts\\python -m pip install pynput\n"
                "On macOS also allow Accessibility and Input Monitoring for Python.",
            )
            return
        self.dwell.reset()
        self._pointer_pos = None
        self.dwell_on = True
        self.dwell_timer.start()
        # If the camera is already driving the pointer, the click can snap onto
        # real controls from here too, not only from the camera button.
        if getattr(self.camera_tracker, "running", False):
            self._start_snap_refresh()
        self.hud.hide()
        self.bus.publish("dwell.started", {"seconds": self.dwell.seconds, "jitter": self.dwell.jitter_px})
        self._update_dwell_ui()
        self._announce("Click for me is on.", cue="on")

    def stop_dwell(self) -> None:
        self.dwell_timer.stop()
        if self._dwell_dragging:
            self._dwell_dragging = False
            self.pointer.release()
        self.dwell_on = False
        self.pointer.stop()
        self._stop_snap_refresh()
        self.hud.hide()
        self.bus.publish("dwell.stopped", {})
        self._update_dwell_ui()
        self._announce("Click for me is off.", cue="off")

    # ---------- gestures ----------
    def _dwell_gesture(self) -> str:
        combo = getattr(self, "dwell_gesture_combo", None)
        if combo is not None and combo.currentText():
            return combo.currentText()
        return str(self.store.data.get("dwell_gesture", "left click"))

    def _on_gesture_changed(self, _value: str = "") -> None:
        self.store.data["dwell_gesture"] = self._dwell_gesture()

    def _run_dwell_gesture(self) -> tuple[bool, str]:
        gesture = self._dwell_gesture()
        if gesture == "right click":
            return self.pointer.right_click()
        if gesture == "double click":
            return self.pointer.double_click()
        if gesture == "scroll up":
            return self.pointer.scroll("up")
        if gesture == "scroll down":
            return self.pointer.scroll("down")
        if gesture == "drag":
            if self._dwell_dragging:
                self._dwell_dragging = False
                return self.pointer.release()
            self._dwell_dragging = True
            return self.pointer.press()
        return self.pointer.click()

    # ---------- pointer handling ----------
    def _on_pointer_move(self, x: int, y: int) -> None:
        self._pointer_pos = (int(x), int(y))

    def _on_real_click(self, _x: int, _y: int) -> None:
        # Our own synthetic click is reported back by the mouse listener; it must
        # not re-arm the engine or the gesture repeats while the hand rests still.
        if time.monotonic() < getattr(self, "_suppress_click_until", 0.0):
            return
        if self.dwell_on:
            self.dwell.reset()

    def _over_own_window(self, x: int, y: int) -> bool:
        """True when the hover sits on our own UI, so we never click ourselves."""
        for widget in QApplication.topLevelWidgets():
            if widget is not self.hud and widget.isVisible() and widget.frameGeometry().contains(x, y):
                return True
        return False

    def _dwell_tick(self) -> None:
        if not self.dwell_on or self._pointer_pos is None:
            return
        x, y = self._pointer_pos
        if self._over_own_window(x, y):
            self.dwell.reset()
            self.hud.hide()
            return
        state = self.dwell.update(x, y)
        if state.action == "click":
            gesture = self._dwell_gesture()
            self._suppress_click_until = time.monotonic() + 0.6
            ok, msg = self._run_dwell_gesture()
            self.hud.hide()
            if ok:
                self._clicks += 1
                self.bus.publish("dwell.click", {"x": x, "y": y, "count": self._clicks, "gesture": gesture})
                self._cue("click")
            else:
                self.bus.publish("dwell.click_failed", {"error": msg, "gesture": gesture})
                self._cue("error")
            self._update_banner()
        else:
            self.hud.show_at(x, y, state.progress)
