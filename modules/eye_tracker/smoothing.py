"""One Euro Filter (Casiez et al.) for low-latency cursor smoothing.

Ported from the algorithm used by ``Tahsan-Habib/eye-controlled-mouse`` to
remove webcam jitter while keeping fast eye movements responsive.  Pure Python
so it works without NumPy/SciPy.
"""

from __future__ import annotations

import math


class LowPassFilter:
    def __init__(self) -> None:
        self.y: float | None = None
        self.s = 0.0

    def filter(self, value: float, alpha: float) -> float:
        if self.y is None:
            self.y = value
        else:
            self.y = alpha * value + (1.0 - alpha) * self.y
        self.s = value
        return self.y

    def reset(self) -> None:
        self.y = None
        self.s = 0.0


class OneEuroFilter:
    """Adaptive low-pass filter: slow movement -> smooth, fast -> responsive."""

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.05, d_cutoff: float = 1.0) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x = LowPassFilter()
        self._dx = LowPassFilter()
        self._last_time: float | None = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, value: float, timestamp: float | None = None) -> float:
        import time

        now = time.monotonic() if timestamp is None else timestamp
        if self._last_time is None or now <= self._last_time:
            self._last_time = now
            return self._x.filter(value, 1.0)
        dt = now - self._last_time
        self._last_time = now

        derivative = (value - self._x.s) / dt
        edx = self._dx.filter(derivative, self._alpha(self.d_cutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        return self._x.filter(value, self._alpha(cutoff, dt))

    def reset(self) -> None:
        self._x.reset()
        self._dx.reset()
        self._last_time = None
