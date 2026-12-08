"""The eye/head tracker bridge and pointer movement from gaze data."""

from __future__ import annotations

import secrets

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QMessageBox

from sidro.core.gaze import map_to_screen, virtual_desktop
from sidro.ui.widgets import restyle


class GazeMixin:
    """The eye/head tracker bridge and pointer movement from gaze data."""

    # ---------- built-in camera head tracker ----------
    def _apply_camera_settings(self) -> None:
        """Load camera calibration and sensitivity into the tracker and the page."""
        d = dict(self.store.data)
        self._camera_loading = True
        try:
            mirror = bool(d.get("camera_invert_x", True))
            invert_y = bool(d.get("camera_invert_y", False))
            click = bool(d.get("camera_click_dwell", True))
            gain = float(d.get("camera_gain", 2.5))
            smoothing = float(d.get("camera_smoothing", 0.30))
            dead_zone = float(d.get("camera_dead_zone", 0.02))
            for widget, value in (
                (getattr(self, "camera_mirror", None), mirror),
                (getattr(self, "camera_invert_y", None), invert_y),
                (getattr(self, "camera_click", None), click),
            ):
                if widget is not None:
                    widget.setChecked(value)
            for widget, value in (
                (getattr(self, "camera_gain_slider", None), int(round(gain * 10))),
                (getattr(self, "camera_smoothing_slider", None), int(round(smoothing * 100))),
                (getattr(self, "camera_dead_zone_slider", None), int(round(dead_zone * 1000))),
            ):
                if widget is not None:
                    widget.setValue(value)
        finally:
            self._camera_loading = False
        self.camera_tracker.configure(
            gain=gain,
            smoothing=smoothing,
            invert_x=mirror,
            invert_y=invert_y,
            dead_zone=dead_zone,
            camera_index=int(d.get("camera_index", 0) or 0),
        )
        self.camera_tracker.set_neutral(
            d.get("camera_neutral_x"), d.get("camera_neutral_y")
        )
        self._saved_neutral = self.camera_tracker.neutral
        index_edit = getattr(self, "camera_index_edit", None)
        if index_edit is not None:
            index_edit.setText(str(int(d.get("camera_index", 0) or 0)))
        self._update_camera_labels()

    def _update_camera_labels(self) -> None:
        gain = getattr(self, "camera_gain_slider", None)
        smoothing = getattr(self, "camera_smoothing_slider", None)
        dead_zone = getattr(self, "camera_dead_zone_slider", None)
        if gain is not None and getattr(self, "camera_gain_label", None) is not None:
            self.camera_gain_label.setText(f"Head movement to pointer travel: {gain.value() / 10:.1f}x")
        if smoothing is not None and getattr(self, "camera_smoothing_label", None) is not None:
            self.camera_smoothing_label.setText(
                f"Smoothing: {smoothing.value()}% (higher is calmer but slower)"
            )
        if dead_zone is not None and getattr(self, "camera_dead_zone_label", None) is not None:
            self.camera_dead_zone_label.setText(
                f"Dead zone while sitting still: {dead_zone.value() / 1000:.3f}"
            )

    def _on_camera_setting_changed(self, _value=None, save: bool = False) -> None:
        if getattr(self, "_camera_loading", False):
            return
        gain = self.camera_gain_slider.value() / 10
        smoothing = self.camera_smoothing_slider.value() / 100
        dead_zone = self.camera_dead_zone_slider.value() / 1000
        mirror = bool(self.camera_mirror.isChecked())
        invert_y = bool(self.camera_invert_y.isChecked())
        click = self._camera_click_enabled()
        try:
            index = int(self.camera_index_edit.text() or 0)
        except ValueError:
            index = 0
        self.store.data.update(
            {
                "camera_gain": gain,
                "camera_smoothing": smoothing,
                "camera_dead_zone": dead_zone,
                "camera_invert_x": mirror,
                "camera_invert_y": invert_y,
                "camera_click_dwell": click,
                "camera_index": index,
            }
        )
        self.camera_tracker.configure(
            gain=gain,
            smoothing=smoothing,
            invert_x=mirror,
            invert_y=invert_y,
            dead_zone=dead_zone,
            camera_index=index,
        )
        self._update_camera_labels()
        # Checkboxes and the camera number are discrete choices: save them at
        # once so a restart cannot silently lose the fix that made tracking work.
        if save or self.sender() in (
            getattr(self, "camera_mirror", None),
            getattr(self, "camera_invert_y", None),
            getattr(self, "camera_click", None),
        ):
            self.store.save()

    def _set_camera_running(self, running: bool, message: str = "") -> None:
        self.camera_btn.setText("Stop camera tracker" if running else "Start camera tracker")
        self.camera_btn.setObjectName("Primary" if running else "")
        restyle(self.camera_btn)
        self.camera_status.setText(message)
        self.bus.publish("camera.toggled", {"running": running})
        self._update_banner()

    def toggle_camera_tracker(self) -> None:
        if self.camera_tracker.running:
            if getattr(self, "_camera_status_timer", None) is not None:
                self._camera_status_timer.stop()
                self._camera_status_timer = None
            self.camera_tracker.stop()
            self._clear_camera_preview()
            self._stop_camera_dwell()
            self._set_camera_running(False, "Camera tracker stopped.")
            self._announce("Camera tracker stopped.", cue="off")
            return
        try:
            idx = int(self.camera_index_edit.text() or 0)
        except ValueError:
            idx = 0
        self.camera_tracker.camera_index = idx
        self.store.data["camera_index"] = idx
        ok, msg = self.camera_tracker.start()
        if not ok:
            self.camera_status.setText(msg)
            self._notify("Camera tracker", msg, warning=True)
            return
        self._set_camera_running(True, msg)
        self._announce("Camera tracker started.", cue="on")
        # Poll the tracker's status from the GUI thread (it runs in a worker thread).
        timer = QTimer(self)
        # Fast enough for a live preview, cheap enough to poll all day.
        timer.setInterval(100)
        timer.timeout.connect(self._poll_camera_status)
        timer.start()
        self._camera_status_timer = timer
        self._start_camera_dwell()

    def _camera_click_enabled(self) -> bool:
        box = getattr(self, "camera_click", None)
        return True if box is None else bool(box.isChecked())

    def _start_camera_dwell(self) -> None:
        """Let holding the head still turn the pointer into a real click.

        This closes the hands-free loop: the camera moves the pointer, and the
        same hover-to-click engine that works for a mouse turns a steady head
        position into a real click - no switch, voice or keyboard needed.
        """
        if not self._camera_click_enabled():
            self._camera_dwell_autostart = False
            return
        started_here = False
        if not self.dwell_on:
            # Click for me is already on: only the tolerance needs tuning.
            self.start_dwell()
            if not self.dwell_on:
                return
            started_here = True
        self._camera_dwell_autostart = started_here
        # A head never holds perfectly still, so the tolerance is widened; the
        # normal mouse keeps its own, tighter value when the camera stops.
        if not getattr(self, "_camera_jitter_bumped", False):
            self._camera_saved_jitter = float(self.dwell.jitter_px)
            self._camera_jitter_bumped = True
        self.dwell.jitter_px = max(float(self.dwell.jitter_px), 55.0)
        self.dwell.reset()
        self.camera_status.setText(
            "Head tracking on. Hold the pointer on a target to click. "
            "Press Calibrate while looking at the centre for a fresh centre."
        )
        self._announce("Head tracking on. Hold still on a target to click.", cue="on")
        self._start_snap_refresh()

    def _stop_camera_dwell(self) -> None:
        """Undo only what the camera itself turned on."""
        if getattr(self, "_camera_dwell_autostart", False):
            self._camera_dwell_autostart = False
            if self.dwell_on:
                self.stop_dwell()
        if getattr(self, "_camera_jitter_bumped", False):
            self._camera_jitter_bumped = False
            saved = getattr(self, "_camera_saved_jitter", None)
            if saved is not None:
                self.dwell.jitter_px = saved
            self._camera_saved_jitter = None
        self._stop_snap_refresh()

    # ---------- snapping onto real controls ----------
    def _start_snap_refresh(self) -> None:
        """Read the front app's controls now and then, so the pointer can snap."""
        if getattr(self, "_snap_timer", None) is not None:
            return
        timer = QTimer(self)
        # The tree is read in a worker thread; 2 s is fresh enough for menus
        # and dialogs without touching UI Automation on every camera frame.
        timer.setInterval(2000)
        timer.timeout.connect(self._refresh_snap_targets)
        timer.start()
        self._snap_timer = timer
        self._refresh_snap_targets()

    def _stop_snap_refresh(self) -> None:
        timer = getattr(self, "_snap_timer", None)
        if timer is not None:
            timer.stop()
            self._snap_timer = None
        snapper = getattr(self, "snapper", None)
        if snapper is not None:
            snapper.clear()

    def _refresh_snap_targets(self) -> None:
        snapper = getattr(self, "snapper", None)
        adapter = getattr(self, "adapter", None)
        if snapper is None or adapter is None or not self.dwell_on:
            return
        window = None
        try:
            # The last app used that is not SIDRO: aiming at our own controls
            # would snap onto windows we refuse to click anyway.
            adapter.remember_foreground()
            window = adapter.front_window()
        except Exception:
            window = None
        _left, _top, width, height = virtual_desktop(self._screen_rects())
        screen = QGuiApplication.primaryScreen()
        try:
            scale = float(screen.devicePixelRatio()) if screen is not None else 1.0
        except Exception:
            scale = 1.0
        try:
            snapper.refresh_async(window, (width, height), scale)
        except Exception:
            pass

    def calibrate_camera_tracker(self) -> None:
        ok, msg = self.camera_tracker.calibrate()
        self.camera_status.setText(msg)
        self._announce(msg, cue="on")

    def _update_camera_preview(self) -> None:
        widget = getattr(self, "camera_preview", None)
        if widget is None:
            return
        preview = getattr(self.camera_tracker, "preview", None)
        if preview:
            widget.update_preview(preview)

    def _clear_camera_preview(self) -> None:
        widget = getattr(self, "camera_preview", None)
        if widget is not None:
            widget.clear()

    def _poll_camera_status(self) -> None:
        if not self.camera_tracker.running:
            if getattr(self, "_camera_status_timer", None) is not None:
                self._camera_status_timer.stop()
                self._camera_status_timer = None
            self._clear_camera_preview()
            return
        self._update_camera_preview()
        status = getattr(self.camera_tracker, "last_status", "")
        no_face = status.startswith("No face detected") or status.startswith(
            "The camera is open but"
        )
        if no_face and self.dwell_on:
            # Nobody is in view, so a hover that was half finished must not
            # fire a click at whatever the pointer happened to rest on.
            self.dwell.reset()
            self.hud.hide()
        if status:
            shown = status + ("  -  hold still to click" if self.dwell_on else "")
            self.camera_status.setText(shown)
            if status != getattr(self, "_last_camera_status", ""):
                self._last_camera_status = status
                if status.startswith("Neutral pose captured"):
                    self._announce(status, cue="done")
        # Persist a fresh calibration as soon as the worker captures it, so
        # the next start reuses the same neutral pose instead of asking again.
        neutral = getattr(self.camera_tracker, "neutral", None)
        if getattr(self.camera_tracker, "calibrated", False) and neutral is not None:
            if neutral != getattr(self, "_saved_neutral", None):
                self._saved_neutral = neutral
                self.store.data["camera_neutral_x"] = float(neutral[0])
                self.store.data["camera_neutral_y"] = float(neutral[1])
                self.store.save()

    def _set_gaze_running(self, running: bool, message: str = "") -> None:
        self.gaze_btn.setText("Stop gaze bridge" if running else "Start gaze bridge")
        self.gaze_btn.setObjectName("Primary" if running else "")
        restyle(self.gaze_btn)
        self.gaze_status.setText(message)
        self.bus.publish("gaze.toggled", {"running": running})
        self._update_banner()

    def toggle_gaze(self) -> None:
        if self.gaze.running:
            self.gaze.stop()
            self._set_gaze_running(False, "Gaze bridge stopped.")
            self._announce("Gaze bridge stopped.", cue="off")
            return
        try:
            port = int(self.gaze_port_edit.text() or 8777)
        except ValueError:
            port = 8777
        self.gaze.port = port
        self.gaze.token = self._gaze_token()
        token_edit = getattr(self, "gaze_token_edit", None)
        if token_edit is not None:
            token_edit.setText(self.gaze.token)
        ok, msg = self.gaze.start()
        if not ok:
            self.gaze_status.setText(msg)
            QMessageBox.warning(self, "Gaze bridge", msg)
            return
        self.store.data["gaze_port"] = port
        self._set_gaze_running(
            True,
            f"{msg}. Send one JSON object per line with x and y in 0..1"
            + (", after the token line," if self.gaze.token else ",")
            + " to that address.",
        )
        self._announce("Gaze bridge is listening.", cue="on")

    def _gaze_token(self) -> str:
        """The per-session token a local tracker must send first."""
        box = getattr(self, "chk_gaze_token", None)
        if box is not None and not box.isChecked():
            return ""
        return secrets.token_hex(4)

    def copy_gaze_token(self) -> None:
        edit = getattr(self, "gaze_token_edit", None)
        token = edit.text() if edit is not None else ""
        if not token:
            self.gaze_status.setText("Start the gaze bridge first: the token is made when it starts.")
            return
        QGuiApplication.clipboard().setText(token)
        self.gaze_status.setText("Token copied. Send it as {\"token\": \"...\"} once.")
        self._announce("Token copied.", cue="done")

    @staticmethod
    def _screen_rects() -> list[tuple[int, int, int, int]]:
        """Every monitor's rectangle, so gaze reaches the whole desktop."""
        rects = []
        for screen in QGuiApplication.screens():
            geometry = screen.geometry()
            rects.append((geometry.x(), geometry.y(), geometry.width(), geometry.height()))
        return rects

    def _on_gaze(self, x: float, y: float, is_px: bool) -> None:
        if is_px:
            sx, sy = int(x), int(y)
        else:
            left, top, width, height = virtual_desktop(self._screen_rects())
            offset_x, offset_y = map_to_screen(x, y, width, height)
            sx, sy = left + offset_x, top + offset_y
        camera_driving = getattr(self.camera_tracker, "running", False)
        if camera_driving and self._pointer_pos is not None:
            px, py = self._pointer_pos
            # Ignore sub-pixel head noise so the pointer, and the click ring,
            # stay still while the person holds their head steady.
            if abs(sx - px) < 3 and abs(sy - py) < 3:
                return
        snapped = None
        if camera_driving and self.dwell_on:
            snapper = getattr(self, "snapper", None)
            if snapper is not None:
                snapped = snapper.snap(sx, sy)
        if snapped is not None:
            # Pull the coarse head position onto the control's centre before
            # the dwell starts, so the click lands on the button itself.
            sx, sy = snapped.x, snapped.y
        ok, msg = self.pointer.move_to(sx, sy)
        if ok:
            self._pointer_pos = (sx, sy)
            if camera_driving:
                # Camera-driven gaze is not a TCP client; the poller owns the
                # camera status line, so do not report "0 connected" here.
                where = f"Head tracking: {sx}, {sy}"
                self.gaze_status.setText(
                    where + (f"  -  snapped to {snapped.label}" if snapped is not None else "")
                )
            else:
                self.gaze_status.setText(
                    f"Gaze input: {sx}, {sy}  ({self.gaze.clients} tracker connected)"
                )
        else:
            self.gaze_status.setText(msg)
