"""Undo / redo history shared by every module.

A single history is important for an accessibility dashboard: if Voice types
text, Eye clicks and Switch selects a menu item, the user needs *one* "Undo"
that reverses the last action regardless of which module produced it.

Undo callbacks are optional because not every physical action is reversible
(a click cannot be "unclicked").  Actions without a callback are still logged
so the user can see what happened.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from core.event_bus import EventBus


@dataclass
class ActionRecord:
    """One entry in the shared history."""

    description: str
    module: str = "system"
    kind: str = "generic"
    timestamp: float = field(default_factory=time.time)
    undo: Optional[Callable[[], None]] = field(default=None, repr=False)
    redo: Optional[Callable[[], None]] = field(default=None, repr=False)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "description": self.description,
            "module": self.module,
            "kind": self.kind,
            "timestamp": self.timestamp,
            "reversible": self.undo is not None,
            "metadata": self.metadata,
        }


class ActionHistory:
    """Bounded stack of actions with thread-safe undo/redo."""

    TOPIC = "history.changed"

    def __init__(self, bus: EventBus, limit: int = 100) -> None:
        self.bus = bus
        self.limit = max(1, int(limit))
        self._undo: List[ActionRecord] = []
        self._redo: List[ActionRecord] = []
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    def push(
        self,
        description: str,
        module: str = "system",
        kind: str = "generic",
        undo: Optional[Callable[[], None]] = None,
        redo: Optional[Callable[[], None]] = None,
        **metadata: Any,
    ) -> ActionRecord:
        record = ActionRecord(description, module, kind, time.time(), undo, redo, dict(metadata))
        with self._lock:
            self._undo.append(record)
            if len(self._undo) > self.limit:
                self._undo.pop(0)
            self._redo.clear()
        self._publish("push", record)
        return record

    def undo(self) -> Optional[str]:
        with self._lock:
            if not self._undo:
                return None
            record = self._undo.pop()
        try:
            if record.undo is not None:
                record.undo()
            result = f"Undone: {record.description}"
        except Exception as exc:  # a failed undo must not crash the GUI
            self.bus.error("History", f"Could not undo '{record.description}': {exc}", exc)
            result = f"Undo failed: {record.description}"
        with self._lock:
            self._redo.append(record)
        self._publish("undo", record)
        self.bus.publish("reader.say", {"text": result})
        return result

    def redo(self) -> Optional[str]:
        with self._lock:
            if not self._redo:
                return None
            record = self._redo.pop()
        try:
            if record.redo is not None:
                record.redo()
            result = f"Redone: {record.description}"
        except Exception as exc:
            self.bus.error("History", f"Could not redo '{record.description}': {exc}", exc)
            result = f"Redo failed: {record.description}"
        with self._lock:
            self._undo.append(record)
        self._publish("redo", record)
        return result

    # ------------------------------------------------------------------
    def recent(self, count: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._undo[-max(1, count) :])
        return [record.to_dict() for record in reversed(items)]

    def clear(self) -> None:
        with self._lock:
            self._undo.clear()
            self._redo.clear()
        self._publish("clear", None)

    @property
    def counts(self) -> Dict[str, int]:
        with self._lock:
            return {"undo": len(self._undo), "redo": len(self._redo)}

    # ------------------------------------------------------------------
    def _publish(self, operation: str, record: Optional[ActionRecord]) -> None:
        self.bus.publish(
            self.TOPIC,
            {
                "operation": operation,
                "record": record.to_dict() if record else None,
                "counts": self.counts,
            },
        )
