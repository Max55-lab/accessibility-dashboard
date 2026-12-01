"""Detects inactivity so heavy modules can be paused between interactions.

Continuous webcam + MediaPipe + Vosk inference drains battery and generates
heat.  The monitor listens to real user activity on the bus (gaze movement,
voice transcripts, switch selection, hotkeys and executed actions) and emits
``system.idle`` / ``system.active`` transitions.  Modules may subscribe; the
GUI shows the state in the Health panel.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Iterable

from core.event_bus import EventBus

ACTIVITY_TOPICS: tuple[str, ...] = (
    "eye.gaze",
    "eye.click",
    "voice.transcript",
    "voice.command",
    "switch.select",
    "switch.highlight",
    "hotkey.pressed",
    "action.executed",
)


class IdleMonitor:
    """Emits idle/active transitions after ``timeout_seconds`` of silence."""

    def __init__(self, bus: EventBus, timeout_seconds: float = 300) -> None:
        self.bus = bus
        self.timeout = max(5.0, float(timeout_seconds))
        self._last_activity = time.monotonic()
        self._idle = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._unsubscribe = [
            bus.subscribe(topic, self._on_activity) for topic in ACTIVITY_TOPICS
        ]

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="IdleMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def notify(self) -> None:
        self._on_activity("manual", None)

    @property
    def idle(self) -> bool:
        return self._idle

    @property
    def seconds_since_activity(self) -> float:
        return time.monotonic() - self._last_activity

    # ------------------------------------------------------------------
    def _on_activity(self, topic: str, payload: Any) -> None:
        # Gaze fires at camera FPS; ignore tiny payload churn for the timestamp
        # but still treat it as activity.
        self._last_activity = time.monotonic()
        if self._idle:
            self._idle = False
            self.bus.publish("system.active", {"source": topic})

    def _loop(self) -> None:
        while not self._stop.wait(2.0):
            if not self._idle and self.seconds_since_activity >= self.timeout:
                self._idle = True
                self.bus.publish(
                    "system.idle",
                    {"timeout": self.timeout, "message": "No input detected; heavy modules may be paused."},
                )

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
