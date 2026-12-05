"""Demo / simulation mode: captioned walkthrough without touching real apps.

Simulation publishes the same bus events as real adapters (``reader.say``,
``voice.command``, ``action.execute`` in dry-run), but never injects input.  It
is designed for teaching, recordings and professor demos where accidentally
closing a real application would be unacceptable.  A local screen capture can
be written to ``assets/demo_capture.avi`` when OpenCV is available.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.event_bus import EventBus

DEMO_STEPS: tuple[Dict[str, Any], ...] = (
    {"text": "Dobrodošli. Danas kontrolišemo aplikacije bez hardkodiranih imena.", "seconds": 3.0},
    {"text": "Korak 1: Application Bridge pronalazi sve instalirane programe.", "seconds": 3.0, "topic": "app.rescan"},
    {"text": "Korak 2: App Controls čita stablo kontrola aktivnog prozora.", "seconds": 3.0, "topic": "ui.tree.request"},
    {"text": "Korak 3: Glasom kažemo 'klikni Sačuvaj'.", "seconds": 3.0, "topic": "voice.command", "payload": {"command": "click_named", "text": "klikni Sačuvaj"}},
    {"text": "Korak 4: Akcija ide kroz executor — suva proba, potvrda, protokol.", "seconds": 3.0, "kind": "dry_run"},
    {"text": "Korak 5: Pogled potvrđuje radnju, istorija bilježi i dozvoljava undo.", "seconds": 3.0, "topic": "ui.undo"},
    {"text": "Kraj demonstracije. Sve je ostalo lokalno.", "seconds": 2.5},
)


class SimulationMode:
    """Drives caption events on a worker thread; no Qt dependency."""

    def __init__(self, bus: EventBus, steps: Optional[List[Dict[str, Any]]] = None) -> None:
        self.bus = bus
        self.steps: List[Dict[str, Any]] = [dict(step) for step in (steps or DEMO_STEPS)]
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._recording = False
        self._unsubscribe = (
            bus.subscribe("simulation.start", lambda topic, payload: self.start()),
            bus.subscribe("simulation.stop", lambda topic, payload: self.stop()),
        )

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, record: bool = False) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            # A fresh token per run: re-starting while the previous thread is
            # unwinding must not revive it by clearing a shared event.
            self._stop = threading.Event()
            self._recording = bool(record)
            self._thread = threading.Thread(
                target=self._run, args=(self._stop,), name="SimulationMode", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            thread = self._thread
        # Wait for the worker so a quick start() cannot overlap two demos.
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        with self._lock:
            if self._thread is thread and (thread is None or not thread.is_alive()):
                self._thread = None
        self.bus.publish("simulation.state", {"running": False})
        self.bus.publish("simulation.caption", {"text": "", "done": True})

    def _run(self, stop: Optional[threading.Event] = None) -> None:
        stop = stop or self._stop
        self.bus.publish("simulation.state", {"running": True, "record": self._recording})
        writer = self._start_recording() if self._recording else None
        try:
            for index, step in enumerate(self.steps, 1):
                if stop.is_set():
                    break
                text = str(step.get("text", ""))
                self.bus.publish(
                    "simulation.caption",
                    {"text": text, "step": index, "total": len(self.steps)},
                )
                self.bus.publish("reader.say", {"text": text})
                if writer is not None:
                    self._capture_frame(writer)
                topic = step.get("topic")
                if topic:
                    self.bus.publish(str(topic), dict(step.get("payload", {}) or {}))
                if step.get("kind") == "dry_run":
                    self.bus.publish(
                        "action.execute",
                        {
                            "kind": "click",
                            "module": "simulation",
                            "kwargs": {"verify": False, "description": "Simulated click"},
                        },
                    )
                if stop.wait(float(step.get("seconds", 2.0))):
                    break
        finally:
            if writer is not None:
                writer.release()
            stop.set()
            self.bus.publish("simulation.state", {"running": False})
            self.bus.publish("simulation.caption", {"text": "", "done": True})

    # ------------------------------------------------------------------
    # Optional local screen recording (never uploads anything)
    # ------------------------------------------------------------------
    def _start_recording(self) -> Any:
        try:
            import cv2
            import numpy as np  # noqa: F401

            path = Path(__file__).resolve().parents[1] / "assets" / "demo_capture.avi"
            path.parent.mkdir(parents=True, exist_ok=True)
            from core.display import target_size

            width, height = target_size("primary")
            writer = cv2.VideoWriter(
                str(path),
                cv2.VideoWriter_fourcc(*"MJPG"),
                8.0,
                (int(width), int(height)),
            )
            self.bus.publish("simulation.recording", {"path": str(path), "active": writer.isOpened()})
            return writer if writer.isOpened() else None
        except Exception as exc:
            self.bus.warning("Simulation", f"Screen capture unavailable: {exc}")
            return None

    @staticmethod
    def _capture_frame(writer: Any) -> None:
        try:
            import cv2
            import numpy as np
            from PIL import ImageGrab  # type: ignore

            image = ImageGrab.grab()
            frame = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            from core.display import target_size

            width, height = target_size("primary")
            frame = cv2.resize(frame, (int(width), int(height)))
            writer.write(frame)
        except Exception:
            pass  # captions still work without a recording

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
