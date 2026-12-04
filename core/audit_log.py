"""Append-only local audit log (evidence for a therapist or teacher).

Lines are only ever appended; there is no API to rewrite a previous entry.
The complete file can be exported as JSONL or CSV, and a deliberate privacy
action (see ``core.privacy.PrivacyManager``) is the only way to erase it.
"""

from __future__ import annotations

import csv
import json
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List

from core.event_bus import EventBus
from core.redaction import redact

AUDITED_TOPICS: tuple[str, ...] = (
    "action.executed",
    "action.failed",
    "action.verified",
    "safety.confirm",
    "safety.state",
    "voice.command",
    "eye.click",
    "switch.select",
    "ui.invoke",
    "context.profile",
    "module.status",
    "task.state",
)


class AuditLog:
    """Thread-safe JSONL journal of dashboard events."""

    def __init__(self, bus: EventBus, path: str = "assets/audit.jsonl") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self._lock = threading.RLock()
        self._unsubscribe = tuple(bus.subscribe(topic, self._record) for topic in AUDITED_TOPICS)

    def _record(self, topic: str, payload: Any) -> None:
        import time

        # Privacy: never persist typed secrets, transcripts or credentials.
        entry = {"topic": topic, "time": round(time.time(), 3), "payload": redact(payload)}
        line = json.dumps(entry, ensure_ascii=False, default=str)
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            except OSError:  # audit must never break an action
                pass

    def entries(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock:
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        result: List[Dict[str, Any]] = []
        for line in lines[-max(1, limit) :]:
            try:
                result.append(json.loads(line))
            except ValueError:
                continue
        return result

    def export(self, path: str | Path) -> int:
        """Copy the append-only log to ``path``; returns the number of entries."""

        entries = self.entries(limit=10_000)
        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in entries) + "\n",
            encoding="utf-8",
        )
        return len(entries)

    def export_csv(self, path: str | Path) -> int:
        entries = self.entries(limit=10_000)
        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["time", "topic", "payload"])
            for item in entries:
                writer.writerow(
                    [item.get("time", ""), item.get("topic", ""), json.dumps(item.get("payload", {}), ensure_ascii=False, default=str)]
                )
        return len(entries)

    def clear(self) -> None:
        """Only called by an explicit privacy 'delete all data' action."""

        with self._lock:
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                pass

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
