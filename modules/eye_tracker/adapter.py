"""EyeTracker -- the visual motor-control adapter.

Wires together the pieces inspired by the four reference repositories:

    CameraThread -> GazeProcessor (FaceMesh + EAR) -> calibration -> cursor
                                          |-> gaze direction actions (cooldown)
                                          |-> dwell / double-blink click

Everything is driven by ``config.json`` settings; no action is hard-coded to a
particular OS, and this module never imports the VoiceControl module.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

from core.errors import AccessibilityError, DeviceUnavailableError
from core.module_base import ModuleBase
from core.services import SERVICES

from .calibration import CalibrationModel, CalibrationSession, clamp_point, default_mapping
from .camera import CameraThread, GazeProcessor
from .gaze import GazeSample, classify_direction

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "camera_index": 0,
    "width": 640,
    "height": 480,
    "fps": 30,
    "sensitivity": 1.6,
    "smoothing": 1.0,  # lower min_cutoff => smoother cursor
    "blink_threshold": 0.22,
    "model_path": "",  # empty => assets/models/face_landmarker.task (auto-download)
    "click_mode": "dwell",  # dwell | double_blink | both | none
    "dwell_ms": 900,
    "dwell_radius": 0.055,
    "cursor_enabled": True,
    "preview": True,
    "monitor_mode": "primary",  # primary | virtual (all monitors)
    "gesture_actions": False,
    "direction_actions": {
        "left": "none",
        "right": "none",
        "up": "scroll_up",
        "down": "scroll_down",
        "centre": "none",
    },
    "gesture_cooldown_ms": 2000,
    "calibration": None,
    # Suggest a quick re-calibration when the cursor sticks to an edge.
    "auto_recalibrate": True,
    "drift_edge_seconds": 6.0,
    # Look away from the camera periodically to reduce eye strain.
    "rest_after_minutes": 20.0,   # 0 disables rest reminders
    "rest_duration_s": 20.0,
    "cross_modal_confirm": True,
}


class EyeTracker(ModuleBase):
    """MediaPipe-based gaze adapter exposing a stable plugin API."""

    module_id = "eye"
    display_name = "Eye Tracking"
    description = (
        "Iris tracking, gaze gestures, dwell-to-click and double-blink click "
        "with a five-point calibration wizard."
    )
    CAPABILITIES = ("vision", "cursor", "click", "calibration")

    def __init__(self, bus: Any, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(bus, config)
        self._camera: Optional[CameraThread] = None
        self._processor: Optional[GazeProcessor] = None
        self._mouse: Any = None
        self._lock = threading.RLock()
        self._latest: Optional[GazeSample] = None
        self._session: Optional[CalibrationSession] = None
        self._calibrating = False
        self._dwell_anchor: Optional[tuple[float, float]] = None
        self._dwell_since = 0.0
        self._last_dwell_publish = 0.0
        self._last_gesture: dict[str, float] = {}
        self._missing_face_since: Optional[float] = None
        self._warned_no_face = False
        self._edge_since: Optional[float] = None
        self._recalibration_offered = False
        self._started_at = 0.0
        self._unsubscribe = (
            bus.subscribe("eye.keyboard_press", self._on_keyboard_press),
            bus.subscribe("safety.cross_modal_required", self._on_cross_modal_required),
        )
        self.model: Optional[CalibrationModel] = CalibrationModel.from_dict(
            self.settings.get("calibration")
        )

    # ------------------------------------------------------------------
    # ModuleBase API
    # ------------------------------------------------------------------
    def default_settings(self) -> Dict[str, Any]:
        return dict(DEFAULTS)

    def start(self) -> None:
        if self._camera is not None and self._camera.is_alive():
            return
        privacy = SERVICES.get("privacy")
        if privacy is not None and privacy.needs_consent("camera"):
            raise AccessibilityError(
                "Camera consent is required. Open Privacy & consent and allow the camera first."
            )
        cfg = self.effective_settings()
        try:
            import cv2  # noqa: F401  (fail early with a clear message)
        except Exception as exc:
            from core.errors import DependencyMissingError

            raise DependencyMissingError("opencv-python", "Run: pip install opencv-python") from exc

        index = int(cfg["camera_index"])
        probe = cv2.VideoCapture(index)
        if not probe.isOpened():
            probe.release()
            raise DeviceUnavailableError(
                f"webcam #{index}",
                "Connect a webcam or change the camera index in Eye Tracking settings.",
            )
        probe.release()

        self.model = CalibrationModel.from_dict(cfg.get("calibration"))
        self._processor = GazeProcessor(
            blink_threshold=float(cfg["blink_threshold"]),
            model_path=str(cfg.get("model_path") or ""),
        )
        self._processor.filters[0].min_cutoff = max(0.2, float(cfg["smoothing"]))
        self._processor.filters[1].min_cutoff = max(0.2, float(cfg["smoothing"]))
        self._camera = CameraThread(
            camera_index=index,
            width=int(cfg["width"]),
            height=int(cfg["height"]),
            fps=int(cfg["fps"]),
            processor=self._processor,
            on_sample=self._handle_sample,
            on_frame=self._handle_frame if cfg.get("preview") else None,
            on_error=self._handle_camera_error,
        )
        self._camera.start()
        self._started_at = time.monotonic()
        self._edge_since = None
        self._recalibration_offered = False
        self.bus.publish("privacy.indicator", {"kind": "camera", "active": True})
        self.log.info("Eye tracker started on camera %s", index)

    def stop(self) -> None:
        if self._camera is not None:
            self._camera.stop()
            self._camera = None
        if self._processor is not None:
            self._processor.close()
            self._processor = None
        self._dwell_anchor = None
        self._edge_since = None
        with self._lock:
            self._latest = None
        if self._started_at:
            self.bus.publish("privacy.indicator", {"kind": "camera", "active": False})
            self._started_at = 0.0

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        cfg = self.effective_settings()
        if "calibration" in settings:
            self.model = CalibrationModel.from_dict(cfg.get("calibration"))
        if self._processor is not None:
            self._processor.filters[0].min_cutoff = max(0.2, float(cfg["smoothing"]))
            self._processor.filters[1].min_cutoff = max(0.2, float(cfg["smoothing"]))
        self.emit("eye.settings", {"settings": cfg})
        self.log.info("Eye tracker configuration updated")

    # ------------------------------------------------------------------
    # Frame / sample handling
    # ------------------------------------------------------------------
    def _handle_frame(self, frame: Any) -> None:
        # The GUI bridge converts this NumPy array to a QImage.  Payload is
        # intentionally raw so no Qt import leaks into the adapter.
        self.emit("eye.frame", frame)

    def _handle_camera_error(self, message: str, exception: BaseException) -> None:
        self.report_error(message, exception)
        self._camera = None

    def _handle_sample(self, sample: GazeSample) -> None:
        cfg = self.effective_settings()
        with self._lock:
            self._latest = sample

        # Feed the calibration wizard without moving the cursor.
        if self._calibrating and self._session is not None and sample.face_detected:
            self._session.add(self._session.active_point, (sample.iris_x, sample.iris_y))

        if not sample.face_detected:
            if self._missing_face_since is None:
                self._missing_face_since = time.monotonic()
            elif not self._warned_no_face and time.monotonic() - self._missing_face_since > 2.0:
                self.bus.warning("Eye Tracking", "No face detected. Check lighting and camera angle.")
                self._warned_no_face = True
        else:
            self._missing_face_since = None
            self._warned_no_face = False

        screen = (
            self.model.map(sample.iris_x, sample.iris_y)
            if self.model
            else default_mapping(sample.iris_x, sample.iris_y, float(cfg["sensitivity"]))
        )
        screen = clamp_point(screen)
        direction = classify_direction(sample.horizontal, sample.vertical)
        payload = sample.to_dict()
        payload.update({"screen_x": screen[0], "screen_y": screen[1], "direction": direction})
        self.emit("eye.gaze", payload)

        if self._calibrating:
            return
        self._check_drift_and_rest(cfg, screen)
        if cfg.get("cursor_enabled"):
            self._move_cursor(screen)
        self._handle_clicks(cfg, sample, screen)
        if cfg.get("gesture_actions"):
            self._handle_direction_action(cfg, direction)

    def _check_drift_and_rest(self, cfg: Dict[str, Any], screen: tuple[float, float]) -> None:
        """Detect calibration drift (cursor pinned to an edge) and eye fatigue.

        Drift is inferred from a prolonged extreme gaze position while the face
        is still detected -- a common symptom of glasses/head-pose changes.  We
        only *offer* re-calibration; the user decides, so no settings change
        silently while they are working.
        """

        now = time.monotonic()
        edge = screen[0] < 0.03 or screen[0] > 0.97 or screen[1] < 0.03 or screen[1] > 0.97
        if edge:
            if self._edge_since is None:
                self._edge_since = now
            elif (
                cfg.get("auto_recalibrate")
                and not self._recalibration_offered
                and now - self._edge_since > float(cfg.get("drift_edge_seconds", 6.0))
            ):
                self._recalibration_offered = True
                self.bus.publish("eye.recalibration_request", {"reason": "edge_drift"})
                self.bus.publish(
                    "reader.say",
                    {"text": "Gaze seems off. Recalibrate? Use the Calibrate button."},
                )
        else:
            self._edge_since = None
            self._recalibration_offered = False

        minutes = float(cfg.get("rest_after_minutes", 0) or 0)
        if minutes > 0 and now - self._started_at > minutes * 60:
            _ = self.effective_settings()  # keep the settings read on the worker thread
            self.bus.publish(
                "eye.rest",
                {
                    "duration_s": float(cfg.get("rest_duration_s", 20.0)),
                    "message": "Rest your eyes: look away from the screen.",
                },
            )
            self._started_at = now

    def _on_cross_modal_required(self, topic: str, payload: Any) -> None:
        description = payload.get("description", "") if isinstance(payload, dict) else str(payload or "")
        self.bus.publish(
            "reader.say",
            {"text": f"Dwell to confirm with your eyes: {description}."},
        )

    def _on_keyboard_press(self, topic: str, payload: Any) -> None:
        """A gaze keyboard key: type text, Backspace or submit through executor."""

        if not isinstance(payload, dict):
            return
        key = str(payload.get("key", ""))
        if key == "BACKSPACE":
            self.bus.publish("action.execute", {"kind": "key", "module": "gaze_keyboard", "kwargs": {"key": "backspace"}})
        elif key == "ENTER":
            self.bus.publish("action.execute", {"kind": "key", "module": "gaze_keyboard", "kwargs": {"key": "enter"}})
        elif key:
            self.bus.publish(
                "action.execute",
                {
                    "kind": "type",
                    "module": "gaze_keyboard",
                    "kwargs": {"text": key, "description": f"Type {key}"},
                },
            )

    def _mouse_controller(self) -> Any:
        if self._mouse is None:
            try:
                from pynput import mouse

                self._mouse = mouse.Controller()
            except Exception as exc:
                self.bus.warning("Eye Tracking", f"Global mouse control unavailable: {exc}")
                self._mouse = False  # type: ignore[assignment]
        return self._mouse or None

    def _move_cursor(self, screen: tuple[float, float]) -> None:
        controller = self._mouse_controller()
        if controller is None:
            return
        try:
            # pynput uses absolute pixels; screen size comes from the GUI bridge
            # via the generic "system.screen_size" value cached by main.py.
            width, height = self._screen_size()
            controller.position = (int(screen[0] * width), int(screen[1] * height))
        except Exception as exc:  # pragma: no cover - OS dependent
            self.bus.warning("Eye Tracking", f"Could not move cursor: {exc}")

    @staticmethod
    def _screen_size(self) -> tuple[int, int]:
        """Map gaze to the configured display area (primary or all monitors)."""

        from core.display import target_size

        return target_size(str(self.effective_settings().get("monitor_mode", "primary")))

    def _handle_clicks(self, cfg: Dict[str, Any], sample: GazeSample, screen: tuple[float, float]) -> None:
        mode = cfg.get("click_mode", "dwell")
        if mode not in ("dwell", "both"):
            self._dwell_anchor = None
        if mode in ("dwell", "both"):
            now = time.monotonic()
            radius = float(cfg["dwell_radius"])
            if self._dwell_anchor is None or (
                abs(screen[0] - self._dwell_anchor[0]) > radius
                or abs(screen[1] - self._dwell_anchor[1]) > radius
            ):
                self._dwell_anchor = screen
                self._dwell_since = now
            elapsed = now - self._dwell_since
            progress = min(1.0, elapsed / max(0.05, float(cfg["dwell_ms"]) / 1000))
            if now - self._last_dwell_publish > 0.08:
                self.emit("eye.dwell", {"progress": progress})
                self._last_dwell_publish = now
            if progress >= 1.0:
                self._click()
                self._dwell_anchor = None
        if mode in ("double_blink", "both") and sample.blink:
            processor = self._processor
            if processor is not None and processor._blink_detector.is_double_blink:
                self._click()
                processor._blink_detector.reset()

    def _click(self) -> None:
        # A dwell/eye press can confirm a dangerous voice action (cross-modal).
        if self.effective_settings().get("cross_modal_confirm", True):
            from core.services import SERVICES

            guard = SERVICES.get("safety_guard")
            description = getattr(guard, "pending", None) if guard is not None else None
            if description:
                self.bus.publish(
                    "safety.cross_modal", {"description": description, "source": "eye"}
                )
        # Route through the shared executor so emergency lock, dry-run and the
        # undo history apply to gaze clicks too.  Verification is disabled here
        # because dwell clicks fire often and announcing the focused element
        # every time would be exhausting.
        self.bus.publish(
            "action.execute",
            {
                "kind": "click",
                "module": "eye",
                "kwargs": {"verify": False, "description": "Gaze click"},
            },
        )
        self.emit("eye.click", {"source": "dwell_or_blink"})

    def _handle_direction_action(self, cfg: Dict[str, Any], direction: str) -> None:
        """Map gaze gestures to actions with a cooldown (ai-eye-control concept)."""

        actions = cfg.get("direction_actions", {}) or {}
        action = actions.get(direction, "none")
        if not action or action == "none":
            return
        now = time.monotonic()
        cooldown = float(cfg["gesture_cooldown_ms"]) / 1000
        if now - self._last_gesture.get(direction, 0.0) < cooldown:
            return
        self._last_gesture[direction] = now
        self.emit("eye.gesture", {"direction": direction, "action": action})
        # Same single execution point as voice and switch input.
        if action in ("scroll_up", "scroll_down"):
            self.bus.publish(
                "action.execute",
                {
                    "kind": "scroll",
                    "module": "eye",
                    "kwargs": {"amount": 1 if action == "scroll_up" else -1},
                },
            )
        elif action == "click":
            self._click()
        elif action == "space":
            self.bus.publish("action.execute", {"kind": "key", "module": "eye", "kwargs": {"key": "space"}})
        else:
            self.bus.warning("Eye Tracking", f"Unknown gesture action '{action}'")

    # ------------------------------------------------------------------
    # Calibration wizard API (called by ui/calibration_dialog.py)
    # ------------------------------------------------------------------
    def begin_calibration(self, points: int = 5) -> CalibrationSession:
        if not self.is_running:
            raise AccessibilityError("Start Eye Tracking before calibrating.")
        from .calibration import FIVE_POINTS, NINE_POINTS

        self._session = CalibrationSession(targets=FIVE_POINTS if points == 5 else NINE_POINTS)
        self._session.active_point = 0
        self._calibrating = True
        return self._session

    def capture_calibration_point(self, point_index: int) -> int:
        if self._session is None:
            raise AccessibilityError("Calibration has not been started.")
        self._session.active_point = point_index
        # Give the camera a few frames of data at this exact target.
        deadline = time.monotonic() + 1.2
        while time.monotonic() < deadline:
            if self._session.count(point_index) >= self._session.min_samples:
                break
            time.sleep(0.05)
        count = self._session.count(point_index)
        self.emit(
            "eye.calibration",
            {"point": point_index, "samples": count, "required": self._session.min_samples},
        )
        return count

    def finish_calibration(self) -> Dict[str, Any]:
        if self._session is None:
            raise AccessibilityError("Calibration has not been started.")
        try:
            model = self._session.compute()
        finally:
            self._calibrating = False
            self._session = None
        data = model.to_dict()
        self.configure({"calibration": data})
        self.emit("eye.calibration", {"done": True, "model": data})
        return data

    def cancel_calibration(self) -> None:
        self._calibrating = False
        self._session = None

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()

    @property
    def latest_gaze(self) -> Optional[GazeSample]:
        with self._lock:
            return self._latest
