"""Smoothing that is quiet when the head is still and quick when it moves.

An exponential average has one fixed trade-off: calm enough to stop the pointer
shaking means it lags behind a real head movement, and low lag means it shakes.
The 1-euro filter (Casiez et al., 2012) adapts the cutoff to the measured speed
instead - heavy smoothing while the head is still, almost none while it moves -
so the pointer sits still on a target and still arrives when it matters.
"""

from __future__ import annotations

import math
from typing import Optional


def _alpha(cutoff: float, dt: float) -> float:
    """The usual 1-euro low-pass coefficient for this cutoff and step."""
    cutoff = max(1e-3, float(cutoff))
    dt = max(1e-4, float(dt))
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class OneEuroFilter:
    """Speed-adaptive low-pass filter for one signal (one pointer axis)."""

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 5.0,
        d_cutoff: float = 1.0,
    ) -> None:
        self.min_cutoff = max(1e-3, float(min_cutoff))
        self.beta = max(0.0, float(beta))
        self.d_cutoff = max(1e-3, float(d_cutoff))
        self._x: Optional[float] = None
        self._dx = 0.0

    def reset(self, value: Optional[float] = None) -> None:
        self._x = None if value is None else float(value)
        self._dx = 0.0

    def __call__(self, value: float, dt: float) -> float:
        value = float(value)
        if self._x is None:
            self._x = value
            self._dx = 0.0
            return value
        dt = max(1e-3, float(dt))
        # Estimate the speed, filtered so a single noisy frame cannot open the
        # cutoff and let jitter straight through.
        raw_dx = (value - self._x) / dt
        dx = _alpha(self.d_cutoff, dt) * raw_dx + (1 - _alpha(self.d_cutoff, dt)) * self._dx
        cutoff = self.min_cutoff + self.beta * abs(dx)
        alpha = _alpha(cutoff, dt)
        self._x = alpha * value + (1 - alpha) * self._x
        self._dx = dx
        return self._x
