"""Pure maths for iris tracking -- no OpenCV/MediaPipe imports here.

Landmark indices follow MediaPipe FaceMesh (468 landmarks + 10 iris points
when ``refine_landmarks=True``):

    left eye corners:   33 (outer), 133 (inner)
    right eye corners:  263 (inner), 362 (outer)
    left eyelids:       159 (top), 145 (bottom)
    right eyelids:      386 (top), 374 (bottom)
    left iris:          468 (centre), 469..472 (ring)
    right iris:         473 (centre), 474..477 (ring)

The Eye Aspect Ratio (EAR) is from Soukupova & Cech, the paper used by
``Dont-Copy-That-Floppy/Eye-Tracking-Cursor``: a blink makes the ratio drop
sharply for a few frames.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

Point = Tuple[float, float]

LEFT_EYE_CONTOUR = (33, 160, 158, 133, 153, 144)
RIGHT_EYE_CONTOUR = (362, 385, 387, 263, 373, 380)
LEFT_IRIS = (468, 469, 470, 471, 472)
RIGHT_IRIS = (473, 474, 475, 476, 477)


@dataclass
class GazeSample:
    """One processed webcam frame.

    All coordinates are normalised to ``[0, 1]`` relative to the *camera*
    frame; calibration converts them to screen space later.
    """

    timestamp: float
    face_detected: bool = False
    iris_x: float = 0.5
    iris_y: float = 0.5
    horizontal: float = 0.5  # 0 = far left, 1 = far right
    vertical: float = 0.5  # 0 = top, 1 = bottom
    left_ear: float = 0.0
    right_ear: float = 0.0
    ear: float = 0.0
    blink: bool = False
    head_x: float = 0.5  # coarse head-pose proxy (nose tip)
    head_y: float = 0.5

    def to_dict(self) -> dict:
        return {
            "t": self.timestamp,
            "face": self.face_detected,
            "x": round(self.iris_x, 5),
            "y": round(self.iris_y, 5),
            "h": round(self.horizontal, 5),
            "v": round(self.vertical, 5),
            "ear": round(self.ear, 4),
            "blink": self.blink,
        }


def _distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_at(landmarks: Sequence[Point], index: int) -> Optional[Point]:
    return landmarks[index] if 0 <= index < len(landmarks) else None


def eye_aspect_ratio(landmarks: Sequence[Point], indices: Sequence[int]) -> float:
    """EAR = mean vertical eye distance / horizontal eye distance."""

    required = (indices[0], indices[1], indices[2], indices[3], indices[4], indices[5])
    if any(point_at(landmarks, i) is None for i in required):
        return 0.0
    p1, p2, p3, p4, p5, p6 = (landmarks[i] for i in required)
    horizontal = _distance(p1, p4)
    if horizontal <= 1e-6:
        return 0.0
    vertical = _distance(p2, p6) + _distance(p3, p5)
    return vertical / (2.0 * horizontal)


def iris_center(landmarks: Sequence[Point], indices: Sequence[int] = LEFT_IRIS) -> Optional[Point]:
    """Average the iris centre and ring landmarks for a more stable estimate."""

    points = [point_at(landmarks, i) for i in indices]
    points = [p for p in points if p is not None]
    if not points:
        return None
    return (
        sum(p[0] for p in points) / len(points),
        sum(p[1] for p in points) / len(points),
    )


def _ratio(value: float, low: float, high: float) -> float:
    if high - low <= 1e-6:
        return 0.5
    return max(0.0, min(1.0, (value - low) / (high - low)))


def gaze_features(landmarks: Sequence[Point]) -> Optional[tuple[Point, float, float, Point]]:
    """Return ``(iris, horizontal, vertical, head)`` from FaceMesh landmarks."""

    left_iris = iris_center(landmarks, LEFT_IRIS)
    right_iris = iris_center(landmarks, RIGHT_IRIS)
    if left_iris is None and right_iris is None:
        return None
    if left_iris is not None and right_iris is not None:
        iris = ((left_iris[0] + right_iris[0]) / 2, (left_iris[1] + right_iris[1]) / 2)
    else:
        iris = left_iris or right_iris  # type: ignore[assignment]

    # Horizontal gaze relative to the eye corners (ai-eye-control concept).
    outer_l, inner_l = point_at(landmarks, 33), point_at(landmarks, 133)
    inner_r, outer_r = point_at(landmarks, 263), point_at(landmarks, 362)
    if outer_l and inner_l and outer_r and inner_r:
        left_ratio = _ratio(iris[0], outer_l[0], inner_l[0])
        right_ratio = _ratio(iris[0], inner_r[0], outer_r[0])
        horizontal = (left_ratio + right_ratio) / 2
    else:
        horizontal = _ratio(iris[0], 0.3, 0.7)

    # Vertical gaze relative to eyelid landmarks.
    top_l, bottom_l = point_at(landmarks, 159), point_at(landmarks, 145)
    top_r, bottom_r = point_at(landmarks, 386), point_at(landmarks, 374)
    if top_l and bottom_l and top_r and bottom_r:
        left_v = _ratio(iris[1], top_l[1], bottom_l[1])
        right_v = _ratio(iris[1], top_r[1], bottom_r[1])
        vertical = (left_v + right_v) / 2
    else:
        vertical = _ratio(iris[1], 0.3, 0.7)

    head = point_at(landmarks, 1) or point_at(landmarks, 168) or iris
    return iris, horizontal, vertical, (head[0], head[1])


class BlinkDetector:
    """EAR threshold with hysteresis, consecutive-frame debounce and double blink.

    The double-blink gesture maps to "close tab" in ``ai-eye-control``; here it
    is exposed as an event so the command mapping stays user-configurable.
    """

    def __init__(self, threshold: float = 0.22, release: float = 0.28, frames: int = 2) -> None:
        self.threshold = threshold
        self.release = release
        self.frames = frames
        self._below = 0
        self._blinking = False
        self._last_blink = 0.0
        self.last_double_blink = 0.0

    def update(self, ear: float, now: Optional[float] = None) -> bool:
        """Return True on the rising edge of a new blink."""

        now = time.monotonic() if now is None else now
        if ear < self.threshold:
            self._below += 1
        else:
            self._below = 0
        if not self._blinking and ear < self.threshold and self._below >= self.frames:
            self._blinking = True
            if 0 < now - self._last_blink <= 0.45:  # double-blink window
                self.last_double_blink = now
            self._last_blink = now
            return True
        if self._blinking and ear >= self.release:
            self._blinking = False
        return False


def classify_direction(horizontal: float, vertical: float, threshold: float = 0.32) -> str:
    """Classify gaze as left/right/up/down/centre (ai-eye-control gesture set)."""

    dx, dy = horizontal - 0.5, vertical - 0.5
    if max(abs(dx), abs(dy)) < threshold / 2:
        return "centre"
    if abs(dx) > abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"
