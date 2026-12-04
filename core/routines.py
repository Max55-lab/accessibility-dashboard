"""Routines: user-defined chains of actions with local triggers.

A routine is *not* a hardcoded macro for a particular program.  It is a small
JSON recipe stored on this computer::

    {
      "jutro": {
        "name": "Jutarnji režim",
        "enabled": true,
        "trigger": {"type": "time", "at": "08:00"},
        "steps": [
          {"kind": "module", "action": "start", "module": "reader"},
          {"kind": "profile", "app": "Word"},
          {"kind": "task", "name": "prijava"},
          {"kind": "say", "text": "Dobro jutro."}
        ]
      }
    }

Triggers: ``manual`` (only via hotkey/button), ``time`` (HH:MM, once a day),
``app`` (focused application name substring) and ``hotkey`` (documentation only;
bind ``routine:<ime>`` in Settings → Hotkeys, the GUI routes it here).

Every step reuses existing bus topics, so safety, dry-run, history and privacy
behave exactly as with a voice or eye command.  The service has no Qt import
and runs its timer on a daemon thread.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.event_bus import EventBus

TRIGGER_TYPES = ("manual", "time", "app", "hotkey")
STEP_KINDS = ("module", "profile", "task", "app", "say", "action", "bus", "delay")


class RoutineManager:
    """Stores, triggers and executes routines through the event bus."""

    def __init__(
        self,
        bus: EventBus,
        path: str = "assets/routines.json",
        check_interval_s: float = 10.0,
    ) -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self.routines: Dict[str, Dict[str, Any]] = self._load()
        self._check_interval = max(1.0, float(check_interval_s))
        self._last_run: Dict[str, str] = {}
        self._stop = threading.Event()
        self._cancelled = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._unsubscribe = (
            bus.subscribe("routine.save", self._on_save),
            bus.subscribe("routine.delete", self._on_delete),
            bus.subscribe("routine.toggle", self._on_toggle),
            bus.subscribe("routine.run", self._on_run),
            bus.subscribe("routine.stop", lambda topic, payload: self.cancel()),
            bus.subscribe("app.focused", self._on_focused),
        )
        self.publish_list()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self) -> Dict[str, Dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    str(key): value
                    for key, value in data.items()
                    if isinstance(value, dict)
                }
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.routines, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self.bus.warning("Routines", f"Could not save routines: {exc}")

    def publish_list(self) -> None:
        items = [
            {
                "id": key,
                "name": str(routine.get("name") or key),
                "enabled": bool(routine.get("enabled", True)),
                "trigger": dict(routine.get("trigger", {}) or {}),
                "steps": len(list(routine.get("steps", []) or [])),
            }
            for key, routine in sorted(self.routines.items())
        ]
        self.bus.publish("routine.list", {"routines": items})

    def names(self) -> List[str]:
        return sorted(self.routines)

    def get(self, name: str) -> Optional[Dict[str, Any]]:
        return self.routines.get(str(name or ""))

    def save_routine(self, name: str, definition: Dict[str, Any]) -> bool:
        key = " ".join(str(name or "").split()).casefold()
        if not key:
            return False
        trigger = dict(definition.get("trigger", {}) or {})
        if trigger.get("type") not in TRIGGER_TYPES:
            trigger["type"] = "manual"
        steps = [
            dict(step) for step in list(definition.get("steps", []) or []) if isinstance(step, dict)
        ]
        self.routines[key] = {
            "name": str(definition.get("name") or name),
            "enabled": bool(definition.get("enabled", True)),
            "trigger": trigger,
            "steps": steps,
        }
        self.save()
        self.publish_list()
        return True

    def delete(self, name: str) -> bool:
        key = str(name or "").casefold()
        if key not in self.routines:
            return False
        del self.routines[key]
        self.save()
        self.publish_list()
        return True

    def toggle(self, name: str, enabled: Optional[bool] = None) -> bool:
        routine = self.get(name)
        if routine is None:
            return False
        routine["enabled"] = not bool(routine.get("enabled", True)) if enabled is None else bool(enabled)
        self.save()
        self.publish_list()
        return bool(routine["enabled"])

    def clear(self) -> None:
        """Privacy reset: forget every routine in memory and on disk.

        Unlike ``delete()`` this does not rewrite the file afterwards, so the
        explicit "delete all local data" action really leaves no trace.
        """

        self.routines.clear()
        self._last_run.clear()
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass
        self.publish_list()

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def cancel(self) -> None:
        """Cancel any in-progress routine (used by emergency stop)."""

        self._cancelled.set()

    def run(self, name: str, background: bool = True) -> int:
        routine = self.get(name)
        if routine is None:
            self.bus.warning("Routines", f"No routine named '{name}'")
            return 0
        if background:
            thread = threading.Thread(
                target=self._run_sync,
                args=(str(name).casefold(), routine),
                name=f"Routine-{name}",
                daemon=True,
            )
            thread.start()
            return len(list(routine.get("steps", []) or []))
        return self._run_sync(str(name).casefold(), routine)

    def _run_sync(self, key: str, routine: Dict[str, Any]) -> int:
        steps = list(routine.get("steps", []) or [])
        label = str(routine.get("name") or key)
        self._last_run[key] = datetime.now().strftime("%Y-%m-%d")
        self.bus.publish("routine.state", {"name": label, "running": True, "steps": len(steps)})
        executed = 0
        self._cancelled.clear()
        for step in steps:
            if self._cancelled.is_set():
                break  # emergency stop / cancel
            try:
                self._execute_step(step)
                executed += 1
            except Exception as exc:  # one bad step must not abort the rest
                self.bus.error("Routines", f"Step in '{label}' failed: {exc}", exc)
        self.bus.publish(
            "routine.done", {"name": label, "executed": executed, "total": len(steps)}
        )
        self.bus.publish("reader.say", {"text": f"Routine {label}: {executed} steps done."})
        return executed

    def _execute_step(self, step: Dict[str, Any]) -> None:
        kind = str(step.get("kind", "")).casefold()
        if kind == "module":
            action = str(step.get("action", "toggle")).casefold()
            topic = "module.toggle" if action not in ("start", "stop") else f"module.{action}"
            self.bus.publish(topic, {"module": str(step.get("module", ""))})
        elif kind == "profile":
            self.bus.publish("context.apply", {"app": str(step.get("app", ""))})
        elif kind == "task":
            self.bus.publish("task.replay", {"name": str(step.get("name", ""))})
        elif kind == "app":
            action = str(step.get("action", "launch")).casefold()
            topic = "app.focus" if action == "focus" else "app.launch"
            self.bus.publish(topic, {"target": str(step.get("target", ""))})
        elif kind == "say":
            self.bus.publish("reader.say", {"text": str(step.get("text", ""))})
        elif kind == "action":
            self.bus.publish(
                "action.execute",
                {
                    "kind": str(step.get("action", "")),
                    "module": "routines",
                    "kwargs": dict(step.get("kwargs", {}) or {}),
                    "description": str(step.get("description", "")),
                },
            )
        elif kind == "bus":
            topic = str(step.get("topic", ""))
            # Guard against accidental recursive routine triggers from config.
            if topic and not topic.startswith("routine."):
                payload = step.get("payload", {})
                self.bus.publish(topic, dict(payload) if isinstance(payload, dict) else {"value": payload})
        elif kind == "delay":
            seconds = max(0.0, min(60.0, float(step.get("seconds", 0))))
            if seconds:
                time.sleep(seconds)
        else:
            self.bus.warning("Routines", f"Unknown step kind: {kind}")

    # ------------------------------------------------------------------
    # Triggers
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._tick_loop, name="Routines-Timer", daemon=True)
        self._thread.start()

    def _tick_loop(self) -> None:
        while not self._stop.wait(self._check_interval):
            now = datetime.now()
            clock = now.strftime("%H:%M")
            today = now.strftime("%Y-%m-%d")
            for key, routine in list(self.routines.items()):
                trigger = dict(routine.get("trigger", {}) or {})
                if not routine.get("enabled", True) or trigger.get("type") != "time":
                    continue
                if str(trigger.get("at", "")) == clock and self._last_run.get(key) != today:
                    self.run(key)

    def _on_focused(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        needle = str(name or "").casefold()
        if not needle:
            return
        for key, routine in list(self.routines.items()):
            trigger = dict(routine.get("trigger", {}) or {})
            if not routine.get("enabled", True) or trigger.get("type") != "app":
                continue
            expected = str(trigger.get("app", "")).casefold().strip()
            if expected and (expected in needle or needle in expected):
                self.run(key)

    # ------------------------------------------------------------------
    # Bus handlers
    # ------------------------------------------------------------------
    def _on_save(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        name = str(payload.get("name", ""))
        definition = payload.get("routine", payload)
        if isinstance(definition, dict):
            self.save_routine(name, definition)

    def _on_delete(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self.delete(name)

    def _on_toggle(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        name = payload.get("name", "")
        enabled = payload.get("enabled")
        self.toggle(name, enabled if isinstance(enabled, bool) else None)

    def _on_run(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        if not name and isinstance(payload, dict):
            # "run first enabled" used by the generic hotkey.
            for key, routine in self.routines.items():
                if routine.get("enabled", True):
                    name = key
                    break
        self.run(name)

    def shutdown(self) -> None:
        self._stop.set()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
