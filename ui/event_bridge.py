"""Marshals bus events from worker threads onto the Qt GUI thread."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from core.event_bus import EventBus


class QtEventBridge(QObject):
    """Subscribe to ``*`` and re-emit as a Qt signal.

    Qt's auto connection delivers the signal to GUI slots on the main thread,
    so widgets are never touched from camera/audio/scanner threads.
    """

    event_received = pyqtSignal(str, object)

    def __init__(self, bus: EventBus) -> None:
        super().__init__()
        self._unsubscribe = bus.subscribe("*", self._forward)

    def _forward(self, topic: str, payload: Any) -> None:
        self.event_received.emit(topic, payload)

    def close(self) -> None:
        self._unsubscribe()
