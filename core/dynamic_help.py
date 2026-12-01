"""Context-aware help: "What can I say now?" / "What next?" / focus mode.

The help text is computed from three sources that already exist in the app:

* the command registry (available spoken commands),
* the current accessibility tree (controls the user can invoke),
* the current application name (from ``app.focused``).

Nothing is hard-coded to a particular program.  External plugins that publish
``help.hint`` automatically contribute suggestions.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

from core.event_bus import EventBus


class DynamicHelp:
    """Aggregates short, spoken suggestions from live application context."""

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self.app_name = ""
        self._controls: List[str] = []
        self._commands: List[str] = []
        self._hints: List[str] = []
        self._focus_mode = False
        self._unsubscribe = (
            bus.subscribe("app.focused", self._on_focused),
            bus.subscribe("ui.tree", self._on_tree),
            bus.subscribe("voice.commands", self._on_commands),
            bus.subscribe("help.hint", self._on_hint),
            bus.subscribe("help.focus_mode", self._on_focus_mode),
            bus.subscribe("help.focus_mode.toggle", lambda topic, payload: self.set_focus_mode(not self.focus_mode)),
            bus.subscribe("help.what_next", lambda topic, payload: self.announce(limit=5)),
        )

    # ------------------------------------------------------------------
    @property
    def focus_mode(self) -> bool:
        return self._focus_mode

    def set_focus_mode(self, enabled: bool) -> None:
        self._focus_mode = bool(enabled)
        self.bus.publish("help.state", {"focus_mode": self._focus_mode})
        self.bus.publish(
            "reader.say",
            {"text": "Focus mode on." if self._focus_mode else "Focus mode off."},
        )

    def update_commands(self, definitions: Iterable[Dict[str, Any]]) -> None:
        self._commands = [
            str(item.get("description", ""))
            for item in definitions
            if isinstance(item, dict) and item.get("description") and item.get("enabled", True)
        ]

    def suggestions(self, limit: int = 12) -> List[str]:
        result: List[str] = []
        if self.app_name:
            result.append(f"Active application: {self.app_name}")
        for label in self._controls[:4]:
            result.append(f"Click {label}")
        for description in self._commands[:4]:
            result.append(description)
        result.extend(self._hints[:3])
        if self._focus_mode:
            result.insert(0, "Focus mode: only essential announcements")
        # Deduplicate case-insensitively while preserving order.
        seen: set[str] = set()
        unique: List[str] = []
        for item in result:
            key = re.sub(r"\s+", " ", item).casefold()
            if key and key not in seen:
                seen.add(key)
                unique.append(item)
        return unique[: max(1, limit)]

    def announce(self, limit: int = 8) -> str:
        lines = self.suggestions(limit)
        text = "You can say: " + "; ".join(lines)
        self.bus.publish("help.suggestions", {"items": lines, "text": text})
        if not self._focus_mode:
            self.bus.publish("reader.say", {"text": text})
        return text

    # ------------------------------------------------------------------
    def _on_focused(self, topic: str, payload: Any) -> None:
        self.app_name = (
            str(payload.get("name", "")) if isinstance(payload, dict) else str(payload or "")
        )

    def _on_tree(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        self._controls = [
            str(item.get("label") or item.get("name"))
            for item in payload.get("elements", []) or []
            if isinstance(item, dict) and (item.get("label") or item.get("name"))
        ][:12]

    def _on_commands(self, topic: str, payload: Any) -> None:
        definitions = payload.get("commands") if isinstance(payload, dict) else payload
        if isinstance(definitions, list):
            self.update_commands(definitions)

    def _on_hint(self, topic: str, payload: Any) -> None:
        hint = payload.get("text") if isinstance(payload, dict) else payload
        if hint:
            text = str(hint)
            if text not in self._hints:
                self._hints.insert(0, text)
                self._hints = self._hints[:6]

    def _on_focus_mode(self, topic: str, payload: Any) -> None:
        enabled = bool(payload.get("enabled")) if isinstance(payload, dict) else bool(payload)
        self.set_focus_mode(enabled)

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
