"""Thread-safe publish/subscribe bus used as the "bridge" between adapters.

Why a bus instead of direct calls?
----------------------------------
* The EyeTracker does not need to know that the VoiceControl module exists;
  a voice command publishes ``module.toggle`` and the manager reacts.
* Worker threads (camera, microphone, scanner) never touch Qt widgets.  The
  GUI subscribes with a small Qt bridge that re-emits events on the GUI
  thread (see ``ui/event_bridge.py``).
* Third-party modules can be added without editing the main window.

Topics used by the built-in modules (all are plain strings)::

    system.error           {"source", "message", "exception"}
    system.warning         {"source", "message"}
    module.status          {"module", "state", "message"}
    module.toggle          {"module"}              -> manager handles this
    eye.frame              numpy.ndarray (BGR)     -> preview only
    eye.gaze               {"x", "y", "direction", "blink", ...}
    eye.calibration        {"points": ...}
    voice.transcript       {"text", "final", "source"}
    voice.wake             {"phrase"}                -> wake-word gate armed
    voice.command          {"command", "text"}
    input.suppressed       {"source", "action", "previous", "reason"}
    action.request         {"name", "args"}          -> fallback command handler
    action.executed        ActionResult.to_dict()
    action.verified        ActionResult.to_dict()
    ui.undo / ui.redo      no payload               -> shared history
    privacy.indicator      {"kind", "active"}       -> camera / microphone lamp
    reader.focus           {"name", "role", "value", "backend"}
    reader.say             {"text", "critical"?}    -> request TTS
    reader.spoken          {"text", "critical"}     -> emitted for every request
    speech.status          {"delegate", "backend", "external", "critical_local_fallback"}
    speech.delegated       {"backend", "text"}      -> external reader used
    speech.critical_fallback {"backend", "text"}    -> JAWS/VoiceOver, use local TTS
    user.switch / save     {"name"}                 -> per-person profiles
    user.delete            {"name"}
    user.load_bundle       {"users": {...}}
    user.list              {"users": [...], "active"}
    user.state             {"name", "applied", "saved"?}
    switch.highlight       {"index", "count", "label"}
    switch.select          {"index", "label"}
    routine.list           {"routines": [...]}       -> GUI routine picker
    routine.run            {"name"}                  -> RoutineManager
    routine.state / done   {"name", "running" | "executed", "total"}
    app.focused            {"name"}                  -> time/app routine triggers
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable, Dict, List, Tuple

logger = logging.getLogger(__name__)

Callback = Callable[[str, Any], None]
Subscription = Tuple[str, Callback]

WILDCARD = "*"


class EventBus:
    """A tiny synchronous, re-entrant pub/sub bus.

    Subscribers are called in the publishing thread.  GUI code must therefore
    go through ``ui.event_bridge.QtEventBridge`` (Qt queues signals across
    threads automatically) rather than subscribing with a widget slot directly.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: List[Subscription] = []
        self._muted = False

    def subscribe(self, topic: str, callback: Callback) -> Callable[[], None]:
        """Subscribe ``callback(topic, payload)`` to a topic or ``*`` for all."""

        if not callable(callback):
            raise TypeError("callback must be callable")
        with self._lock:
            self._subscribers.append((topic, callback))
        return lambda: self.unsubscribe(topic, callback)

    def unsubscribe(self, topic: str, callback: Callback) -> None:
        with self._lock:
            self._subscribers = [
                sub for sub in self._subscribers if sub != (topic, callback)
            ]

    def publish(self, topic: str, payload: Any = None) -> None:
        """Dispatch an event.  A broken subscriber never breaks the publisher."""

        if self._muted:
            return
        with self._lock:
            subscribers = list(self._subscribers)
        for sub_topic, callback in subscribers:
            if sub_topic not in (WILDCARD, topic):
                continue
            try:
                callback(topic, payload)
            except Exception:  # pragma: no cover - defensive boundary
                logger.exception("EventBus subscriber failed for topic %r", topic)

    def error(self, source: str, message: str, exception: BaseException | None = None) -> None:
        """Publish a normalised error event for the GUI banner."""

        self.publish(
            "system.error",
            {"source": source, "message": message, "exception": repr(exception) if exception else ""},
        )

    def warning(self, source: str, message: str) -> None:
        self.publish("system.warning", {"source": source, "message": message})

    def clear(self) -> None:
        with self._lock:
            self._subscribers.clear()
