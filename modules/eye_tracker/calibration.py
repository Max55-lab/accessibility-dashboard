"""Gaze-to-screen calibration wizard logic (5 points, extensible to 9).

The original prototypes used hard-coded thresholds which failed with head
pose, glasses and lighting changes (see the limitations in
``IkmalAzis/ai-eye-control`` and the 3x3 grid in
``Dont-Copy-That-Floppy/Eye-Tracking-Cursor``).  Here the user looks at 5
targets and we least-squares fit a small polynomial that maps *camera-space*
gaze to *screen-space* coordinates.

The fit is intentionally dependency-light: NumPy if available, otherwise a
tiny Gaussian-elimination solver.  Persisted as plain JSON in config.json.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.errors import CalibrationError

Point = Tuple[float, float]

#: Normalised screen positions for the required five-point wizard.
FIVE_POINTS: tuple[Point, ...] = (
    (0.50, 0.12),  # top
    (0.12, 0.50),  # left
    (0.50, 0.50),  # centre
    (0.88, 0.50),  # right
    (0.50, 0.88),  # bottom
)

NINE_POINTS: tuple[Point, ...] = tuple(
    (x, y) for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)
)


def _features(gx: float, gy: float, polynomial: bool = True) -> List[float]:
    if polynomial:
        return [1.0, gx, gy, gx * gx, gy * gy, gx * gy]
    return [1.0, gx, gy]


def _solve_least_squares(rows: List[List[float]], targets: List[float]) -> List[float]:
    """Solve normal equations with partial-pivot Gaussian elimination."""

    n = len(rows[0])
    aug = [[sum(row[i] * row[j] for row in rows) for j in range(n)] + [
        sum(row[i] * target for row, target in zip(rows, targets))
    ] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-10:
            continue  # keep the coefficient at zero if a term is under-determined
        aug[col], aug[pivot] = aug[pivot], aug[col]
        div = aug[col][col]
        aug[col] = [v / div for v in aug[col]]
        for r in range(n):
            if r == col:
                continue
            factor = aug[r][col]
            if factor:
                aug[r] = [a - factor * b for a, b in zip(aug[r], aug[col])]
    return [row[-1] for row in aug]


@dataclass
class CalibrationModel:
    """Polynomial map from camera gaze to normalised screen coordinates."""

    coefficients_x: List[float]
    coefficients_y: List[float]

    def map(self, gx: float, gy: float) -> Point:
        fx = _features(gx, gy, len(self.coefficients_x) == 6)
        fy = _features(gx, gy, len(self.coefficients_y) == 6)
        return (
            max(0.0, min(1.0, sum(a * b for a, b in zip(self.coefficients_x, fx)))),
            max(0.0, min(1.0, sum(a * b for a, b in zip(self.coefficients_y, fy)))),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "coefficients_x": list(self.coefficients_x),
            "coefficients_y": list(self.coefficients_y),
            "created_at": time.time(),
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["CalibrationModel"]:
        if not data:
            return None
        try:
            return cls(list(data["coefficients_x"]), list(data["coefficients_y"]))
        except (KeyError, TypeError):
            return None


@dataclass
class CalibrationSession:
    """Collects gaze samples for each target and produces a model on demand."""

    targets: Sequence[Point] = FIVE_POINTS
    min_samples: int = 8
    samples: Dict[int, List[Point]] = field(default_factory=dict)
    active_point: int = 0
    started_at: float = field(default_factory=time.monotonic)

    def add(self, point_index: int, gaze: Point) -> int:
        if not 0 <= point_index < len(self.targets):
            raise IndexError("calibration point index out of range")
        self.samples.setdefault(point_index, []).append((float(gaze[0]), float(gaze[1])))
        return len(self.samples[point_index])

    def count(self, point_index: int) -> int:
        return len(self.samples.get(point_index, []))

    def is_complete(self) -> bool:
        return all(self.count(i) >= self.min_samples for i in range(len(self.targets)))

    def compute(self) -> CalibrationModel:
        if not self.is_complete():
            raise CalibrationError(
                f"Look at every target for a moment ({self.min_samples} samples each)."
            )
        rows: List[List[float]] = []
        tx: List[float] = []
        ty: List[float] = []
        for point_index, target in enumerate(self.targets):
            for gx, gy in self.samples[point_index]:
                rows.append(_features(gx, gy))
                tx.append(target[0])
                ty.append(target[1])
        use_poly = len(rows) >= 6
        if not use_poly:
            rows = [r[:3] for r in rows]
        return CalibrationModel(
            _solve_least_squares(rows, tx), _solve_least_squares(rows, ty)
        )


def default_mapping(gx: float, gy: float, sensitivity: float = 1.0) -> Point:
    """Fallback mapping used before the user calibrates.

    Centers the gaze range around the screen centre and applies the sensitivity
    slider from the Configuration UI.
    """

    return (
        max(0.0, min(1.0, 0.5 + (gx - 0.5) * sensitivity)),
        max(0.0, min(1.0, 0.5 + (gy - 0.5) * sensitivity)),
    )


def clamp_point(point: Point) -> Point:
    return max(0.0, min(1.0, point[0])), max(0.0, min(1.0, point[1]))
