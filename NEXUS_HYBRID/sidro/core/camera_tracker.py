"""Built-in webcam head tracker.

Uses OpenCV's bundled Haar cascade to find the face, then maps the face
centre to a screen position relative to a calibrated "neutral" pose. No
external tracker software and no model download are required - only OpenCV
(``pip install opencv-python``).

A webcam frames the user mirrored, so a head movement to the user's right
moves the face to the left of the raw frame; ``invert_x`` (on by default)
puts the pointer back under the movement. If a camera driver already mirrors
its frames, the checkbox in the app turns that flip off.

The user looks at the centre of the screen and presses Calibrate; afterwards
head movement moves the pointer. The neutral pose is saved by the window, so
the next start keeps the same centre instead of asking again.
"""

from __future__ import annotations

import math
import sys
import threading
import time
from typing import Callable, Optional, Tuple

from sidro.core.smoothing import OneEuroFilter

try:
    import numpy as np
except Exception:  # OpenCV pulls numpy in; without it, tracking falls back to detection
    np = None


class CameraHeadTracker:
    def __init__(
        self,
        on_gaze: Callable[[float, float, bool], None],
        camera_index: int = 0,
        gain: float = 2.5,
        smoothing: float = 0.3,
        invert_x: bool = True,
        invert_y: bool = False,
        dead_zone: float = 0.02,
    ) -> None:
        self.on_gaze = on_gaze
        self.camera_index = int(camera_index)
        self.gain = float(gain)
        self.smoothing = float(smoothing)
        self.invert_x = bool(invert_x)
        self.invert_y = bool(invert_y)
        self.dead_zone = max(0.0, min(0.2, float(dead_zone)))

        self._cap = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.last_error = ""
        self.last_status = "Camera tracker stopped."

        self._neutral: Optional[Tuple[float, float]] = None
        # The face is followed with optical flow between real detections, so
        # the pointer moves at camera frame rate instead of detection rate.
        self._box: Optional[Tuple[float, float, float, float]] = None
        self._track_points = None
        self._prev_gray = None
        self._frames_since_detect = 0
        # 1-euro filters: heavy smoothing while the head is still, almost none
        # while it moves, so the pointer is steady without lagging behind.
        self._filter_x = OneEuroFilter()
        self._filter_y = OneEuroFilter()
        self._last_filter_time: Optional[float] = None
        self._apply_filter_settings()
        self._last_sent: Tuple[float, float] = (0.5, 0.5)
        self._read_failures = 0
        # Latest small still for the on-screen preview: data + boxes, so the UI
        # can draw what was detected instead of guessing.
        self.preview = None
        self._preview_tick = 0
        self._cascades = []

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def neutral(self) -> Optional[Tuple[float, float]]:
        """The calibrated centre in 0..1 camera coordinates, if any."""
        return self._neutral

    @property
    def calibrated(self) -> bool:
        """True once there is a neutral pose to measure movement from."""
        return self._neutral is not None

    def configure(
        self,
        *,
        gain: Optional[float] = None,
        smoothing: Optional[float] = None,
        invert_x: Optional[bool] = None,
        invert_y: Optional[bool] = None,
        dead_zone: Optional[float] = None,
        camera_index: Optional[int] = None,
    ) -> None:
        """Apply live settings while the tracker is running."""
        if gain is not None:
            self.gain = max(0.5, min(8.0, float(gain)))
        if smoothing is not None:
            self.smoothing = max(0.0, min(0.95, float(smoothing)))
            self._apply_filter_settings()
        if invert_x is not None:
            self.invert_x = bool(invert_x)
        if invert_y is not None:
            self.invert_y = bool(invert_y)
        if dead_zone is not None:
            self.dead_zone = max(0.0, min(0.2, float(dead_zone)))
        if camera_index is not None:
            self.camera_index = int(camera_index)

    def _apply_filter_settings(self) -> None:
        """Translate the smoothing slider into a 1-euro cutoff.

        0 means "no smoothing at all" (an almost open filter); 0.95 means a
        very low cutoff, which is calm but follows a moving head slowly.
        """
        smoothing = max(0.0, min(0.95, float(self.smoothing)))
        cutoff = 60.0 if smoothing <= 0.02 else max(0.2, 1.2 * (1.0 - smoothing))
        self._filter_x.min_cutoff = cutoff
        self._filter_y.min_cutoff = cutoff

    def _reset_state(self) -> None:
        """Forget the filters and the tracked box, so a new run starts clean."""
        self._filter_x.reset()
        self._filter_y.reset()
        self._last_filter_time = None
        self._box = None
        self._track_points = None
        self._prev_gray = None
        self._frames_since_detect = 0

    def set_neutral(self, x: Optional[float], y: Optional[float]) -> None:
        """Restore a calibration saved from an earlier run."""
        if x is None or y is None:
            self._neutral = None
            return
        self._neutral = (float(x), float(y))

    def _open_camera(self, cv2):
        """Open the webcam with a backend that actually delivers frames.

        Windows' Media Foundation backend opens plenty of webcams and then
        refuses to hand over a frame (0xC00D3704). That used to look like "the
        tracker started but nothing happens", so DirectShow is tried first on
        Windows and every backend has to prove itself with a real frame before
        it is accepted.
        """
        if sys.platform.startswith("win"):
            wanted = ("CAP_DSHOW", "CAP_MSMF", "CAP_ANY")
        else:
            wanted = ("CAP_ANY",)
        backends = []
        for name in wanted:
            value = getattr(cv2, name, None)
            if value is not None and value not in backends:
                backends.append(value)
        if not backends:
            backends = [None]

        last_error = ""
        for backend in backends:
            try:
                cap = (
                    cv2.VideoCapture(self.camera_index)
                    if backend is None
                    else cv2.VideoCapture(self.camera_index, backend)
                )
            except Exception as exc:
                last_error = str(exc)
                continue
            if not cap.isOpened():
                try:
                    cap.release()
                except Exception:
                    pass
                continue
            # A small frame is faster to read and detect; 640x480 is plenty
            # for finding a face and keeps the pointer responsive.
            try:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                cap.set(cv2.CAP_PROP_FPS, 30)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass
            for _ in range(5):
                try:
                    ok, frame = cap.read()
                except Exception as exc:
                    ok, frame = False, None
                    last_error = str(exc)
                if ok and frame is not None:
                    return cap, ""
                time.sleep(0.05)
            try:
                cap.release()
            except Exception:
                pass
        return None, last_error

    def start(self) -> Tuple[bool, str]:
        if self.running:
            return True, "Camera tracker already running."
        try:
            import cv2  # type: ignore
        except Exception as exc:
            return False, (
                "Camera tracking needs OpenCV. Install it once with:\n"
                "  python -m pip install opencv-python\n"
                f"({exc})"
            )

        cascades = []
        for name in (
            "haarcascade_frontalface_default.xml",
            "haarcascade_frontalface_alt2.xml",
            "haarcascade_profileface.xml",
        ):
            try:
                cascade = cv2.CascadeClassifier(cv2.data.haarcascades + name)
                if not cascade.empty():
                    cascades.append(cascade)
            except Exception:
                pass
        if not cascades:
            return False, "Could not load a face detector."

        cap, open_error = self._open_camera(cv2)
        if cap is None:
            return False, (
                f"Could not get a picture from camera {self.camera_index}. "
                "Close any other app that may be using the camera (Teams, Zoom, "
                "the Camera app) and try again."
                + (f" ({open_error})" if open_error else "")
            )

        self._cascades = cascades
        self._cap = cap
        self._stop.clear()
        self._reset_state()
        self._last_sent = (0.5, 0.5)
        self._read_failures = 0
        needs_calibration = self._neutral is None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if needs_calibration:
            self.last_status = (
                f"Camera {self.camera_index} started. Look at the screen centre, then press Calibrate."
            )
        else:
            self.last_status = (
                f"Camera {self.camera_index} started with the saved calibration. "
                "Press Calibrate if the pointer sits off-centre."
            )
        return True, self.last_status

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=2.0)
        cap, self._cap = self._cap, None
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        self._cascades = []
        self.preview = None
        self._reset_state()
        self.last_status = "Camera tracker stopped."

    def calibrate(self) -> Tuple[bool, str]:
        """Re-centre the tracker on where the person is looking now."""
        self._neutral = None
        self._reset_state()
        self._last_sent = (0.5, 0.5)
        message = (
            "Calibrating. Look at the centre of the screen without moving your head "
            "for a moment."
        )
        self.last_status = message
        return True, message

    def _detect_faces(self, gray):
        """Try several cascades/parameters; return as soon as a face is found."""
        attempts = (
            (0, 1.1, 3, (30, 30)),
            (0, 1.05, 2, (24, 24)),
            (1, 1.1, 3, (30, 30)),
            (2, 1.05, 2, (24, 24)),
        )
        for ci, sf, mn, ms in attempts:
            if ci >= len(self._cascades):
                continue
            try:
                faces = self._cascades[ci].detectMultiScale(
                    gray, scaleFactor=sf, minNeighbors=mn, minSize=ms
                )
            except Exception:
                faces = ()
            if len(faces) > 0:
                return list(faces)
        return []

    PREVIEW_WIDTH = 260
    # Re-detect every few frames instead of every frame: optical flow moves the
    # box in between, so the pointer still runs at the camera's frame rate.
    DETECT_EVERY = 4
    TRACK_MAX_POINTS = 24
    TRACK_MAX_JUMP = 60.0  # px; a bigger shift means the flow lost the face

    def _update_preview(self, cv2, frame, box) -> None:
        """Publish a small still with the face box and neutral point in it.

        Detection failures were invisible before: the tracker sat there doing
        nothing. With this the person sees their own picture, where the face
        was found, and where the calibrated centre is.
        """
        try:
            fh, fw = frame.shape[:2]
            pw = self.PREVIEW_WIDTH
            ph = max(1, int(fh * pw / max(1, fw)))
            small = cv2.resize(frame, (pw, ph))
            if self.invert_x:
                # Show the picture the way the tracking uses it: a mirror.
                # Otherwise a head moving right looks like it moves left here
                # while the pointer moves right, which reads as a bug.
                small = cv2.flip(small, 1)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            kx = pw / float(max(1, fw))
            ky = ph / float(max(1, fh))
            face = None
            if box is not None:
                x, y, w, h = box
                if self.invert_x:
                    x = fw - (x + w)
                face = (x * kx, y * ky, w * kx, h * ky)
            neutral = None
            if self._neutral is not None:
                nx = 1.0 - self._neutral[0] if self.invert_x else self._neutral[0]
                neutral = (nx * pw, self._neutral[1] * ph)
            self.preview = {
                "data": rgb.tobytes(),
                "width": pw,
                "height": ph,
                "face": face,
                "neutral": neutral,
            }
        except Exception:
            pass

    def _search_faces(self, cv2, gray, fw, fh):
        """Run the face cascade on a narrowed copy; return the biggest box."""
        detect_width = 480
        scale = 1.0
        if fw > detect_width:
            # Detect on a narrower copy: much faster on a 720p/1080p webcam,
            # with no practical loss for face finding.
            scale = fw / float(detect_width)
            small = cv2.resize(gray, (detect_width, max(1, int(fh / scale))))
        else:
            small = gray
        faces = self._detect_faces(small)
        if not faces:
            return None
        if scale != 1.0:
            faces = [
                (int(x * scale), int(y * scale), int(w * scale), int(h * scale))
                for (x, y, w, h) in faces
            ]
        return max(faces, key=lambda face: face[2] * face[3])

    def _start_tracking(self, cv2, gray, box) -> None:
        """Pick easy-to-follow points on the face for optical flow."""
        x, y, w, h = box
        self._box = (float(x), float(y), float(w), float(h))
        self._track_points = None
        if np is None:
            return
        # A mask keeps the corners on the face itself; background points would
        # let the box slide off the head.
        mask = np.zeros(gray.shape, dtype="uint8")
        mask[
            int(y + h * 0.1) : int(y + h * 0.9),
            int(x + w * 0.1) : int(x + w * 0.9),
        ] = 255
        try:
            points = cv2.goodFeaturesToTrack(
                gray,
                maxCorners=self.TRACK_MAX_POINTS,
                qualityLevel=0.01,
                minDistance=4,
                mask=mask,
            )
        except Exception:
            return
        if points is None or len(points) < 4:
            return
        self._track_points = np.asarray(points, dtype="float32").reshape(-1, 1, 2)

    def _follow_face(self, cv2, gray):
        """Move the face box with optical flow; None when a detection is due."""
        points = self._track_points
        if points is None or self._box is None or self._prev_gray is None:
            return None
        if self._frames_since_detect >= self.DETECT_EVERY:
            return None
        try:
            nxt, status, _err = cv2.calcOpticalFlowPyrLK(
                self._prev_gray, gray, points, None
            )
        except Exception:
            return None
        if nxt is None or status is None:
            return None
        before = np.asarray(points, dtype="float32").reshape(-1, 2)
        after = np.asarray(nxt, dtype="float32").reshape(-1, 2)
        good = np.asarray(status).reshape(-1) > 0
        if int(good.sum()) < 4:
            return None
        # The median ignores the one or two points the flow dragged away.
        dx, dy = (float(v) for v in np.median(after[good] - before[good], axis=0))
        if abs(dx) > self.TRACK_MAX_JUMP or abs(dy) > self.TRACK_MAX_JUMP:
            return None
        x, y, w, h = self._box
        self._box = (x + dx, y + dy, w, h)
        self._track_points = after[good].reshape(-1, 1, 2)
        return self._box

    def _head_to_screen(self, raw_x: float, raw_y: float) -> Tuple[float, float]:
        """Map one raw face centre (0..1) to a screen position (0..1).

        Pure and side-effect free, so the direction can be tested without a
        camera. A calibrated neutral pose is required.
        """
        if self._neutral is None:
            return 0.5, 0.5
        nx, ny = self._neutral
        dx = (raw_x - nx) * self.gain
        dy = (raw_y - ny) * self.gain
        if self.invert_x:
            dx = -dx
        if self.invert_y:
            dy = -dy
        # A small dead zone stops the pointer drifting while the person sits
        # still; beyond it the movement is scaled again so the screen edges
        # stay reachable.
        dx = math.copysign(max(0.0, abs(dx) - self.dead_zone), dx)
        dy = math.copysign(max(0.0, abs(dy) - self.dead_zone), dy)
        # A soft curve instead of a hard clamp: small movements stay precise
        # near the middle and the screen edges are still reachable, without a
        # sudden saturation that made the pointer feel stuck at the borders.
        tx = min(1.0, max(0.0, 0.5 + 0.5 * math.tanh(dx)))
        ty = min(1.0, max(0.0, 0.5 + 0.5 * math.tanh(dy)))
        return tx, ty

    def _run(self) -> None:
        import cv2  # type: ignore

        # Built once: creating it per frame wasted work on every read.
        # CLAHE handles strong backlight better than equalizeHist.
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        no_face_frames = 0
        while not self._stop.is_set():
            cap = self._cap
            if cap is None:
                break
            ok, frame = cap.read()
            if not ok or frame is None:
                self.last_error = "Could not read a frame from the camera."
                self._read_failures += 1
                if self._read_failures == 15:
                    # Saying this out loud matters: a camera that opens but
                    # never delivers looked exactly like "nothing happens".
                    self.last_status = (
                        "The camera is open but sends no picture. Close other apps "
                        "using it, or change the camera number, then press Start again."
                    )
                time.sleep(0.1)
                continue
            self._read_failures = 0

            try:
                gray = clahe.apply(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
                fh, fw = frame.shape[:2]
                # Follow the face from the previous frame first; the full
                # search only runs when the flow is lost or the counter says
                # a new detection is due.
                box = self._follow_face(cv2, gray)
                if box is None:
                    box = self._search_faces(cv2, gray, fw, fh)
                    self._frames_since_detect = 0
                    self._track_points = None
                    if box is not None:
                        self._start_tracking(cv2, gray, box)
                else:
                    self._frames_since_detect += 1
                self._prev_gray = gray
            except Exception as exc:
                self.last_error = str(exc)
                time.sleep(0.1)
                continue

            self._preview_tick += 1
            if self._preview_tick % 3 == 1:
                self._update_preview(cv2, frame, box)

            if box is None:
                self._last_filter_time = None
                no_face_frames += 1
                if no_face_frames > 15:
                    self.last_status = (
                        "No face detected. Move into view of the camera / improve lighting."
                    )
                time.sleep(0.05)
                continue

            no_face_frames = 0
            x, y, w, h = box
            raw_x = (x + w / 2.0) / max(1.0, fw)
            raw_y = (y + h / 2.0) / max(1.0, fh)

            if self._neutral is None:
                self._neutral = (raw_x, raw_y)
                self._filter_x.reset(0.5)
                self._filter_y.reset(0.5)
                self._last_filter_time = None
                self.last_status = (
                    "Neutral pose captured. Move your head slowly; the pointer follows. "
                    "If it moves the wrong way, untick Mirror camera horizontally."
                )
                time.sleep(0.03)
                continue

            tx, ty = self._head_to_screen(raw_x, raw_y)
            now = time.monotonic()
            dt = (
                1.0 / 30.0
                if self._last_filter_time is None
                else min(0.25, max(1.0 / 240.0, now - self._last_filter_time))
            )
            self._last_filter_time = now
            sx = self._filter_x(tx, dt)
            sy = self._filter_y(ty, dt)
            # Cap how far the pointer may travel per frame, so one wrong
            # detection nudges it instead of throwing it across the screen.
            step = max(0.01, min(0.25, 0.05 + self.smoothing * 0.15))
            sx = self._last_sent[0] + max(-step, min(step, sx - self._last_sent[0]))
            sy = self._last_sent[1] + max(-step, min(step, sy - self._last_sent[1]))
            self._last_sent = (sx, sy)
            try:
                self.on_gaze(sx, sy, False)
            except Exception as exc:
                self.last_error = str(exc)
            self.last_status = f"Head: {sx:.2f}, {sy:.2f}  (face {int(w)}x{int(h)})"
            time.sleep(0.03)
