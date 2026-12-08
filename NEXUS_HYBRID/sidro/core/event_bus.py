from __future__ import annotations
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Deque, Dict, List

Callback = Callable[[str, Any], None]


@dataclass
class Event:
    topic: str
    payload: Any = None
    ts: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


class EventBus:
    """Small thread-safe pub/sub bus (inspired by modular-accessibility-dashboard)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subs: List[tuple[str, Callback]] = []
        self._history: Deque[Event] = deque(maxlen=300)

    def subscribe(self, topic: str, callback: Callback) -> Callable[[], None]:
        with self._lock:
            self._subs.append((topic, callback))
        def _unsub() -> None:
            with self._lock:
                self._subs = [(t, cb) for (t, cb) in self._subs if not (t == topic and cb == callback)]
        return _unsub

    def publish(self, topic: str, payload: Any = None) -> None:
        event = Event(topic, payload)
        with self._lock:
            self._history.append(event)
            subs = list(self._subs)
        for sub_topic, cb in subs:
            if sub_topic != "*" and sub_topic != topic:
                continue
            try:
                cb(topic, payload)
            except Exception:
                # Never let a subscriber break publishers/UI.
                pass

    def recent(self) -> List[Event]:
        with self._lock:
            return list(self._history)
