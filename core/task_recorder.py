"""Task recorder and replay: teach the dashboard a sequence once.

The recorder stores *intentions*, not screen coordinates::

    {"kind": "invoke", "kwargs": {"name": "Save"}, "module": "voice", ...}

Because actions are replayed through ``action.execute``, a recording made in
one application works in any other application that exposes a similar control
tree.  This is the concrete implementation of "snimi ovu radnju" from the
professor-facing use case UC-06.  Files stay local (``assets/tasks.json``).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.event_bus import EventBus


class TaskRecorder:
    """Records successful actions and plays them back step by step."""

    def __init__(self, bus: EventBus, path: str = "assets/tasks.json") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self.tasks: Dict[str, List[Dict[str, Any]]] = self._load()
        self._name: Optional[str] = None
        self._steps: List[Dict[str, Any]] = []
        self._replaying = False
        self._unsubscribe = (
            bus.subscribe("task.record", self._on_control),
            bus.subscribe("action.executed", self._on_action),
            bus.subscribe("task.replay", self._on_replay_request),
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self) -> Dict[str, List[Dict[str, Any]]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    str(name): list(steps)
                    for name, steps in data.items()
                    if isinstance(steps, list)
                }
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.tasks, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self.bus.warning("Task recorder", f"Could not save recording: {exc}")

    # ------------------------------------------------------------------
    @property
    def recording(self) -> Optional[str]:
        return self._name

    def start(self, name: str = "task") -> str:
        self._name = " ".join(str(name or "task").split()) or "task"
        self._steps = []
        self.bus.publish("task.state", {"name": self._name, "recording": True})
        self.bus.publish("reader.say", {"text": f"Recording {self._name}."})
        return self._name

    def stop(self) -> List[Dict[str, Any]]:
        if self._name is None:
            return []
        name, steps = self._name, list(self._steps)
        self.tasks[name] = steps
        self._name = None
        self._steps = []
        self.save()
        self.bus.publish("task.state", {"name": name, "recording": False, "steps": len(steps)})
        self.bus.publish("reader.say", {"text": f"Saved {name}: {len(steps)} steps."})
        return steps

    def record_step(
        self,
        kind: str,
        module: str = "system",
        kwargs: Optional[Dict[str, Any]] = None,
        description: str = "",
        ok: bool = True,
    ) -> None:
        if self._name is None or self._replaying:
            return
        # Never record the control commands themselves or a failed action.
        if not ok or kind in ("confirm", "cancel", "rescan"):
            return
        payload = dict(kwargs or {})
        # Non-serialisable handles (UI elements) are stored by accessible name;
        # replay resolves that name against the *current* application tree.
        element = payload.pop("element", None)
        if element is not None:
            payload["name"] = str(
                getattr(element, "label", "") or getattr(element, "name", "")
            )
        self._steps.append(
            {
                "kind": kind,
                "module": module,
                "kwargs": payload,
                "description": description or kind,
                "t": round(time.time(), 3),
            }
        )

    # ------------------------------------------------------------------
    def steps(self, name: str) -> List[Dict[str, Any]]:
        return list(self.tasks.get(name, []))

    def names(self) -> List[str]:
        return sorted(self.tasks)

    def timeline(self, name: str) -> List[Dict[str, Any]]:
        """Steps with a relative timestamp, for the step-by-step viewer."""

        steps = self.steps(name)
        if not steps:
            return []
        start = float(steps[0].get("t", 0))
        return [
            {**step, "at_seconds": round(float(step.get("t", 0)) - start, 2)}
            for step in steps
        ]

    def replay(self, name: str, announce: bool = True) -> int:
        """Publish every recorded step through the shared executor."""

        steps = self.steps(name)
        if not steps:
            self.bus.warning("Task recorder", f"No recording named '{name}'")
            return 0
        self._replaying = True
        published = 0
        try:
            for step in steps:
                kwargs = dict(step.get("kwargs", {}) or {})
                kind = str(step.get("kind", ""))
                # A recorded "invoke" with a name is re-resolved by AppControl.
                if kind == "invoke" and kwargs.get("name"):
                    self.bus.publish("ui.invoke", {"name": kwargs["name"]})
                else:
                    self.bus.publish(
                        "action.execute",
                        {
                            "kind": kind,
                            "module": "recorder",
                            "kwargs": kwargs,
                            "description": step.get("description", kind),
                        },
                    )
                published += 1
                self.bus.publish(
                    "task.replayed",
                    {"name": name, "step": published, "total": len(steps), "step_data": step},
                )
        finally:
            self._replaying = False
        if announce:
            self.bus.publish("reader.say", {"text": f"Replayed {name}: {published} steps."})
        return published

    def delete(self, name: str) -> bool:
        if name not in self.tasks:
            return False
        del self.tasks[name]
        self.save()
        return True

    def clear(self) -> None:
        """Explicit privacy reset: forget all recordings in memory and on disk."""

        self._name = None
        self._steps = []
        self.tasks.clear()
        self.save()

    # ------------------------------------------------------------------
    # Bus handlers
    # ------------------------------------------------------------------
    def _on_action(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        params = payload.get("params")
        self.record_step(
            str(payload.get("action", "")),
            str(payload.get("module", "system")),
            dict(params) if isinstance(params, dict) else {},
            str(payload.get("description", "")),
            bool(payload.get("ok", False)),
        )

    def _on_control(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        command = str(payload.get("command", "")).lower()
        if command == "start":
            self.start(str(payload.get("name", "task")))
        elif command == "stop":
            self.stop()
        elif command == "delete":
            self.delete(str(payload.get("name", "")))

    def _on_replay_request(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.replay(str(payload.get("name", "")))
        else:
            self.replay(str(payload or ""))

    def shutdown(self) -> None:
        if self._name is not None:
            self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
