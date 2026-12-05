"""Local-only evaluation counters for a professor-facing usability report.

No data leaves the machine.  The class counts commands by module, records task
durations and errors, and renders a short report suitable for a presentation
or README screenshot.
"""

from __future__ import annotations

import csv
import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.event_bus import EventBus

COUNTED_TOPICS: tuple[str, ...] = (
    "voice.command",
    "eye.click",
    "switch.select",
    "action.executed",
    "action.failed",
    "system.error",
)

#: Leading characters that spreadsheets interpret as a formula.  Task names
#: are user-controlled, so they must not be able to execute on export.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> Any:
    """Neutralise spreadsheet formula injection without changing numbers."""

    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


class Metrics:
    """Collects three metrics: completion time, error count, input mix."""

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self.counters: Dict[str, int] = {topic: 0 for topic in COUNTED_TOPICS}
        self._tasks: List[Dict[str, Any]] = []
        self._active: Optional[Dict[str, Any]] = None
        self._lock = threading.RLock()
        self._unsubscribe = [bus.subscribe(topic, self._count) for topic in COUNTED_TOPICS]

    # ------------------------------------------------------------------
    def _count(self, topic: str, payload: Any) -> None:
        with self._lock:
            self.counters[topic] = self.counters.get(topic, 0) + 1

    def start_task(self, name: str = "task") -> None:
        with self._lock:
            self._active = {"name": name, "started": time.monotonic()}
        self.bus.publish("metrics.task", {"event": "start", "name": name})

    def finish_task(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if self._active is None:
                return None
            record = dict(self._active)
            record["seconds"] = round(time.monotonic() - record["started"], 2)
            self._tasks.append(record)
            self._active = None
        self.bus.publish("metrics.task", {"event": "finish", **record})
        return record

    def error_count(self) -> int:
        with self._lock:
            return self.counters.get("action.failed", 0) + self.counters.get("system.error", 0)

    def report(self) -> str:
        with self._lock:
            counters = dict(self.counters)
            tasks = list(self._tasks)
            active = dict(self._active) if self._active else None
        lines = [
            f"Completed tasks: {len(tasks)}",
            f"Average completion time: {self._average(tasks):.2f} s",
            f"Errors: {self.error_count()}",
            "Input mix: voice={voice}, gaze={gaze}, switch={switch}".format(
                voice=counters.get("voice.command", 0),
                gaze=counters.get("eye.click", 0),
                switch=counters.get("switch.select", 0),
            ),
            f"Successful actions: {counters.get('action.executed', 0)}",
            f"Active task: {active['name'] if active else 'none'}",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    @staticmethod
    def _average(tasks: List[Dict[str, Any]]) -> float:
        if not tasks:
            return 0.0
        return sum(float(task.get("seconds", 0)) for task in tasks) / len(tasks)

    # ------------------------------------------------------------------
    # UC-08: CSV report, graphical summary and timeline replay data
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return everything the report/chart pages need in one plain dict."""

        with self._lock:
            counters = dict(self.counters)
            tasks = [dict(task) for task in self._tasks]
            active = dict(self._active) if self._active else None
        return {
            "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "counters": counters,
            "tasks": tasks,
            "active": active,
            "completed": len(tasks),
            "average_seconds": round(self._average(tasks), 2),
            "errors": counters.get("action.failed", 0) + counters.get("system.error", 0),
        }

    def timeline(self) -> List[Dict[str, Any]]:
        """Events in chronological order, suitable for a replay slider.

        Counter events are snapshots (there is no per-event timestamp yet), so
        the timeline uses completed tasks plus task start/finish events recorded
        by the recorder service.
        """

        with self._lock:
            tasks = [dict(task) for task in self._tasks]
        return [
            {
                "at": task.get("started", 0),
                "kind": "task",
                "label": task.get("name", "task"),
                "seconds": task.get("seconds", 0),
            }
            for task in tasks
        ]

    def chart_data(self) -> Dict[str, Any]:
        """Simple series consumed by the Qt chart/drawing code (no Qt import)."""

        data = self.snapshot()
        return {
            "labels": ["Voice", "Gaze", "Switch", "Actions", "Errors"],
            "values": [
                data["counters"].get("voice.command", 0),
                data["counters"].get("eye.click", 0),
                data["counters"].get("switch.select", 0),
                data["counters"].get("action.executed", 0),
                data["errors"],
            ],
            "task_seconds": [float(task.get("seconds", 0)) for task in data["tasks"]],
        }

    def export_csv(self, path: str | Path) -> int:
        """Write a flat, spreadsheet-friendly report; returns the row count."""

        data = self.snapshot()
        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        rows: List[List[Any]] = [
            ["metric", "value", "generated", data["generated"]],
            ["completed_tasks", data["completed"], "", ""],
            ["average_seconds", data["average_seconds"], "", ""],
            ["errors", data["errors"], "", ""],
        ]
        for topic, count in data["counters"].items():
            rows.append(["counter:" + topic, count, "", ""])
        for task in data["tasks"]:
            rows.append(
                [
                    "task:" + str(_csv_safe(str(task.get("name", "task")))),
                    task.get("seconds", 0),
                    task.get("started", ""),
                    "",
                ]
            )
        with target.open("w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows(
                [[_csv_safe(cell) for cell in row] for row in rows]
            )
        return len(rows)

    def export_json(self, path: str | Path) -> int:
        data = self.snapshot()
        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return len(data["tasks"])

    def clear(self) -> None:
        """Used by the explicit 'delete all local data' privacy action."""

        with self._lock:
            self.counters = {topic: 0 for topic in COUNTED_TOPICS}
            self._tasks = []
            self._active = None

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
