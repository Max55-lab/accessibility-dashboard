"""Webcam capture thread and MediaPipe face/iris processing.

The camera runs on its own thread so a slow or disconnected device never
freezes the Qt event loop.  Failures are reported through callbacks and turned
into user-visible GUI messages by the adapter.

MediaPipe compatibility
-----------------------
* ``mediapipe < 1.x`` exposes the legacy ``mp.solutions.face_mesh.FaceMesh``
  API used by the reference projects.
* ``mediapipe >= 1.x`` removed ``mp.solutions`` and uses the Tasks API
  (``vision.FaceLandmarker``) with a ``face_landmarker.task`` model.

Both are supported automatically.  For the Tasks API the official model is
downloaded once into ``assets/models/face_landmarker.task`` (or a custom path
from config.json) with a clear error if offline.  Landmark indices 0-477,
including iris points 468-477, are identical in both APIs.
"""

from __future__ import annotations

import logging
import pathlib
import threading
import time
from typing import Any, Callable, List, Optional, Tuple

from core.errors import DependencyMissingError, DeviceUnavailableError

from .gaze import GazeSample, classify_direction, eye_aspect_ratio, gaze_features
from .smoothing import OneEuroFilter

logger = logging.getLogger(__name__)

FACE_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
DEFAULT_MODEL_PATH = pathlib.Path(__file__).resolve().parents[2] / "assets" / "models" / "face_landmarker.task"


class GazeProcessor:
    """Converts a BGR frame into a :class:`GazeSample` using MediaPipe."""

    def __init__(
        self,
        blink_threshold: float = 0.22,
        min_confidence: float = 0.5,
        model_path: Optional[str] = None,
        allow_download: bool = True,
    ) -> None:
        # Privacy-sensitive callers (face profiles) must never fetch a model
        # from the network, so downloading is an explicit opt-in here.
        self.allow_download = allow_download
        self._face_mesh: Any = None  # legacy (<1.0) API
        self._landmarker: Any = None  # Tasks (>=1.0) API
        self._mp: Any = None
        self._api: Optional[str] = None
        self._video_timestamp = 0
        self.model_path = pathlib.Path(model_path) if model_path else DEFAULT_MODEL_PATH
        self.min_confidence = min_confidence
        self.filters = (
            OneEuroFilter(min_cutoff=1.2, beta=0.08),
            OneEuroFilter(min_cutoff=1.2, beta=0.08),
        )
        self._blink_detector = BlinkState(blink_threshold)

    # ------------------------------------------------------------------
    # Model loading (legacy or Tasks API)
    # ------------------------------------------------------------------
    def _ensure_model_file(self) -> pathlib.Path:
        path = pathlib.Path(self.model_path)
        if path.is_file() and path.stat().st_size > 1000:
            return path
        if not self.allow_download:
            raise DependencyMissingError(
                "MediaPipe Face Landmarker model",
                f"Offline mode will not download a model. Place face_landmarker.task "
                f"in {path.parent} or set modules.eye.model_path to a local file. "
                "Legacy MediaPipe (<1.0) needs no model file.",
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Downloading MediaPipe Face Landmarker model to %s", path)
        try:
            from urllib.request import urlretrieve

            urlretrieve(FACE_LANDMARKER_URL, str(path))
        except Exception as exc:
            raise DependencyMissingError(
                "MediaPipe Face Landmarker model",
                f"Could not download automatically ({exc}). Download it from "
                f"{FACE_LANDMARKER_URL} and save it as {path}, or set a custom path "
                "in Eye Tracking settings.",
            ) from exc
        if not path.is_file() or path.stat().st_size < 1000:
            raise DependencyMissingError(
                "MediaPipe Face Landmarker model", f"Download to {path} produced an empty file."
            )
        return path

    def _ensure_model(self) -> None:
        if self._api is not None:
            return
        try:
            import mediapipe as mp
        except Exception as exc:
            raise DependencyMissingError(
                "mediapipe", "Run: pip install mediapipe (Python 3.10+ required)."
            ) from exc
        self._mp = mp

        solutions = getattr(mp, "solutions", None)
        if solutions is not None and hasattr(solutions, "face_mesh"):
            # Legacy path used by the four reference repositories.
            self._face_mesh = solutions.face_mesh.FaceMesh(
                max_num_faces=1,
                refine_landmarks=True,  # iris landmarks 468-477
                min_detection_confidence=self.min_confidence,
                min_tracking_confidence=self.min_confidence,
            )
            self._api = "legacy"
            return

        # Modern Tasks API (mediapipe >= 1.0).
        try:
            from mediapipe.tasks.python import vision
            from mediapipe.tasks.python.core.base_options import BaseOptions
        except Exception as exc:  # pragma: no cover - packaging variant
            raise DependencyMissingError(
                "mediapipe.tasks", "Upgrade mediapipe: pip install --upgrade mediapipe"
            ) from exc
        model_path = self._ensure_model_file()
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=self.min_confidence,
            min_face_presence_confidence=self.min_confidence,
            min_tracking_confidence=self.min_confidence,
        )
        try:
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
        except Exception as exc:
            raise DependencyMissingError(
                "MediaPipe Face Landmarker model",
                f"Could not initialise the model at {model_path}: {exc}",
            ) from exc
        self._api = "tasks"
        logger.info("MediaPipe FaceLandmarker ready (model: %s)", model_path)

    # ------------------------------------------------------------------
    def landmarks(self, frame_bgr: Any) -> Optional[List[Tuple[float, float]]]:
        """Return normalised 2-D landmarks of the first face, or ``None``.

        This is the shared landmark step used by gaze tracking and by the
        offline face-profile matcher.  Keeping it public avoids a second
        MediaPipe compatibility layer in a privacy-sensitive code path.
        """

        self._ensure_model()
        try:
            import cv2
        except Exception as exc:
            raise DependencyMissingError("opencv-python", "Run: pip install opencv-python") from exc

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        if self._api == "legacy":
            result = self._face_mesh.process(rgb)
            faces = result.multi_face_landmarks
            return [(lm.x, lm.y) for lm in faces[0].landmark] if faces else None

        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        # detect_for_video requires strictly increasing millisecond timestamps.
        self._video_timestamp = max(self._video_timestamp + 1, int(time.monotonic() * 1000))
        result = self._landmarker.detect_for_video(image, self._video_timestamp)
        faces = result.face_landmarks
        return [(lm.x, lm.y) for lm in faces[0]] if faces else None

    def process(self, frame_bgr: Any) -> GazeSample:
        """Process one frame.  ``frame_bgr`` is a NumPy array from OpenCV."""

        now = time.monotonic()
        sample = GazeSample(timestamp=now)
        landmarks = self.landmarks(frame_bgr)

        if not landmarks:
            for f in self.filters:
                f.reset()
            return sample

        features = gaze_features(landmarks)
        if features is None:
            return sample
        iris, horizontal, vertical, head = features
        left_ear = eye_aspect_ratio(landmarks, (33, 160, 158, 133, 153, 144))
        right_ear = eye_aspect_ratio(landmarks, (362, 385, 387, 263, 373, 380))
        ear = (left_ear + right_ear) / 2

        sample.face_detected = True
        sample.iris_x = self.filters[0](iris[0], now)
        sample.iris_y = self.filters[1](iris[1], now)
        sample.horizontal = horizontal
        sample.vertical = vertical
        sample.left_ear, sample.right_ear, sample.ear = left_ear, right_ear, ear
        sample.head_x, sample.head_y = head
        sample.blink = self._blink_detector.update(ear, now)
        return sample

    def close(self) -> None:
        for resource in (self._face_mesh, self._landmarker):
            if resource is not None:
                try:
                    resource.close()
                except Exception:  # pragma: no cover
                    pass
        self._face_mesh = None
        self._landmarker = None
        self._api = None


class BlinkState:
    """Small local wrapper around the blink thresholds in :mod:`gaze`."""

    def __init__(self, threshold: float) -> None:
        from .gaze import BlinkDetector

        self.detector = BlinkDetector(threshold=threshold)
        self.rising_edges = 0
        self._blink_times: list[float] = []

    def update(self, ear: float, now: float) -> bool:
        rising = self.detector.update(ear, now)
        if rising:
            self.rising_edges += 1
            self._blink_times.append(now)
            self._blink_times = [t for t in self._blink_times if now - t <= 0.5]
        return rising

    @property
    def is_double_blink(self) -> bool:
        return len(self._blink_times) >= 2

    def reset(self) -> None:
        self._blink_times.clear()
        self.rising_edges = 0


class CameraThread(threading.Thread):
    """Continuously grabs frames and hands them to a gaze processor."""

    def __init__(
        self,
        camera_index: int,
        width: int,
        height: int,
        fps: int,
        processor: GazeProcessor,
        on_sample: Callable[[GazeSample], None],
        on_frame: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[str, BaseException], None]] = None,
    ) -> None:
        super().__init__(name="EyeTracker-Camera", daemon=True)
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.fps = max(1, fps)
        self.processor = processor
        self.on_sample = on_sample
        self.on_frame = on_frame
        self.on_error = on_error
        self._stop_event = threading.Event()
        self._capture: Any = None

    def run(self) -> None:
        try:
            import cv2
        except Exception as exc:
            self._fail(DependencyMissingError("opencv-python", "Run: pip install opencv-python"), exc)
            return
        try:
            self._capture = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW if _is_windows() else 0)
            if not self._capture.isOpened():
                raise DeviceUnavailableError(
                    f"webcam #{self.camera_index}",
                    "Check that it is connected and not used by another app, then try another index.",
                )
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self._capture.set(cv2.CAP_PROP_FPS, self.fps)
            interval = 1.0 / self.fps
            while not self._stop_event.is_set():
                ok, frame = self._capture.read()
                if not ok:
                    raise DeviceUnavailableError(
                        f"webcam #{self.camera_index}", "The camera stopped sending frames."
                    )
                frame = cv2.flip(frame, 1)  # mirror for intuitive movement
                if self.on_frame:
                    try:
                        self.on_frame(frame)
                    except Exception:  # pragma: no cover
                        logger.debug("Frame preview callback failed", exc_info=True)
                sample = self.processor.process(frame)
                try:
                    self.on_sample(sample)
                except Exception:  # pragma: no cover
                    logger.debug("Gaze callback failed", exc_info=True)
                self._stop_event.wait(interval)
        except Exception as exc:
            self._fail(exc, exc)
        finally:
            if self._capture is not None:
                self._capture.release()
                self._capture = None

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=timeout)

    def _fail(self, error: BaseException, original: BaseException) -> None:
        message = str(error)
        logger.error("Eye tracker camera thread stopped: %s", message)
        if self.on_error:
            try:
                self.on_error(message, original)
            except Exception:  # pragma: no cover
                pass


def _is_windows() -> bool:
    import platform

    return platform.system() == "Windows"
