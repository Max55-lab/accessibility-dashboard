"""Automatic context profiles: remember preferred settings per application.

A user may want a slow dwell time in a browser but a fast one in a text editor.
Instead of asking the user to reconfigure modules after every window switch,
this service watches ``app.focused`` and applies the saved overrides for that
program.  Profiles are stored in a local JSON file (never uploaded).

Bus topics::

    app.focused      -> apply matching profile
    context.save     -> snapshot one or more modules for the focused app
    context.profile  -> emitted after a profile is applied or saved
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from core.event_bus import EventBus
from core.services import SERVICES


class ContextProfiles:
    """Local per-application overrides, matched by exact name or substring."""

    def __init__(self, bus: EventBus, path: str | Path = "assets/context_profiles.json") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self.profiles: Dict[str, Dict[str, Dict[str, Any]]] = self._load()
        self.current_app: str = ""
        self._unsubscribe = (
            bus.subscribe("app.focused", self._on_focused),
            bus.subscribe("context.save", self._on_save),
            bus.subscribe("context.load_bundle", self._on_load_bundle),
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    str(name): {
                        str(module_id): dict(settings)
                        for module_id, settings in dict(modules).items()
                        if isinstance(settings, dict)
                    }
                    for name, modules in data.items()
                    if isinstance(modules, dict)
                }
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.profiles, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self.bus.warning("Context profiles", f"Could not save profiles: {exc}")

    # ------------------------------------------------------------------
    # Lookup / application
    # ------------------------------------------------------------------
    @staticmethod
    def _key(name: str) -> str:
        return re.sub(r"\s+", " ", str(name or "")).strip().casefold()

    def match(self, app_name: str) -> Optional[str]:
        needle = self._key(app_name)
        if not needle:
            return None
        for key in self.profiles:
            if key == needle:
                return key
        for key in self.profiles:
            if key in needle or needle in key:
                return key
        return None

    def apply(self, app_name: str) -> Optional[str]:
        """Apply the profile for ``app_name``; returns the matched profile key."""

        key = self.match(app_name)
        if key is None:
            return None
        applied: List[str] = []
        for module_id, settings in self.profiles[key].items():
            self.bus.publish("module.configure", {"module": module_id, "settings": settings})
            applied.append(module_id)
        self.bus.publish(
            "context.profile",
            {"app": app_name, "profile": key, "modules": applied},
        )
        return key

    def snapshot(self, app_name: str, module_ids: Optional[Iterable[str]] = None) -> str:
        """Remember the current settings of modules for the given application."""

        key = self._key(app_name)
        if not key:
            return ""
        ids = list(module_ids) if module_ids else list(SERVICES.get("modules", {}) or {})
        settings: Dict[str, Dict[str, Any]] = {}
        for module_id in ids:
            module = SERVICES.get(str(module_id))
            if module is None or not hasattr(module, "effective_settings"):
                continue
            values = dict(module.effective_settings())
            values.pop("enabled", None)  # never auto-enable a module via a profile
            settings[str(module_id)] = values
        self.profiles[key] = settings
        self.save()
        self.bus.publish(
            "context.profile",
            {"app": app_name, "profile": key, "modules": list(settings), "saved": True},
        )
        return key

    def clear(self) -> None:
        """Explicit privacy reset: forget every saved profile."""

        self.profiles.clear()
        self.save()

    def load_bundle(self, payload: Dict[str, Any]) -> int:
        """Replace local profiles with those from an imported bundle."""

        incoming = payload.get("profiles", payload) if isinstance(payload, dict) else payload
        if not isinstance(incoming, dict):
            return 0
        count = 0
        for name, modules in incoming.items():
            if isinstance(modules, dict):
                self.profiles[str(name)] = {
                    str(module_id): dict(values)
                    for module_id, values in modules.items()
                    if isinstance(values, dict)
                }
                count += 1
        self.save()
        return count

    def forget(self, app_name: str) -> bool:
        key = self.match(app_name) or self._key(app_name)
        if key not in self.profiles:
            return False
        del self.profiles[key]
        self.save()
        return True

    # ------------------------------------------------------------------
    def _on_focused(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self.current_app = str(name)
        self.apply(self.current_app)

    def _on_save(self, topic: str, payload: Any) -> None:
        name = payload.get("app", self.current_app) if isinstance(payload, dict) else self.current_app
        ids = payload.get("modules") if isinstance(payload, dict) else None
        self.snapshot(str(name), ids)

    def _on_load_bundle(self, topic: str, payload: Any) -> None:
        self.load_bundle(payload if isinstance(payload, dict) else {})

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
