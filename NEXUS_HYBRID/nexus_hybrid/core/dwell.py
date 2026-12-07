from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

# What a finished dwell does. The ring and the engine are the same for all.
DWELL_GESTURES = (
    "left click",
    "right click",
    "double click",
    "drag",
    "scroll up",
    "scroll down",
)


@dataclass(frozen=True)
class DwellState:
    """Result of one dwell evaluation.

    action: "hold" while the user is still hovering, "click" on the moment the
    hover should become a real mouse click.
    progress: 0.0 - 1.0, used for the on-screen ring.
    """

    action: str
    progress: float


class DwellEngine:
    """Turns a steady hover into a click.

    Designed for people with tremors or limited fine motor control:

    * movements smaller than ``jitter_px`` do not restart the timer, so a shaky
      hand can still finish a dwell;
    * a bigger movement restarts it, so moving to a new target is not a click;
    * after a click the engine disarms and only re-arms once the pointer has
      actually moved, which prevents a "click storm" while the hand rests.

    Time is injected so the behaviour can be tested without sleeping.
    """

    def __init__(
        self,
        seconds: float = 1.2,
        jitter_px: float = 20.0,
        cooldown_s: float = 0.8,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.seconds = max(0.2, float(seconds))
        self.jitter_px = max(2.0, float(jitter_px))
        self.cooldown_s = max(0.0, float(cooldown_s))
        self._clock = clock
        self._anchor: Optional[Tuple[float, float]] = None
        self._started = 0.0
        self._last_point: Tuple[float, float] = (0.0, 0.0)
        self._armed = True

    def reset(self) -> None:
        """Forget the current hover (used when a real click happens)."""
        self._anchor = None
        self._armed = True
        self._started = self._clock()

    def update(self, x: float, y: float) -> DwellState:
        now = self._clock()

        if not self._armed:
            lx, ly = self._last_point
            if math.hypot(x - lx, y - ly) <= self.jitter_px:
                return DwellState("hold", 0.0)
            self._armed = True
            self._anchor = (x, y)
            self._started = now
            self._last_point = (x, y)
            return DwellState("hold", 0.0)

        if self._anchor is None:
            self._anchor = (x, y)
            self._started = now
            self._last_point = (x, y)
            return DwellState("hold", 0.0)

        ax, ay = self._anchor
        if math.hypot(x - ax, y - ay) > self.jitter_px:
            self._anchor = (x, y)
            self._started = now
            self._last_point = (x, y)
            return DwellState("hold", 0.0)

        elapsed = max(0.0, now - self._started)
        progress = 1.0 if self.seconds <= 0 else min(1.0, elapsed / self.seconds)
        if elapsed >= self.seconds:
            self._armed = False
            self._anchor = None
            self._last_point = (x, y)
            self._started = now
            return DwellState("click", 1.0)
        return DwellState("hold", progress)
