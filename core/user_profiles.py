"""Per-person profiles for shared computers.

``ContextProfiles`` remembers settings *per application*; on a shared PC the
dashboard also needs to know *who* is sitting in front of it.  This service
stores one named snapshot of module settings per person and reapplies it when
the user switches profiles.

Privacy rules are deliberately strict:

* only settings are restored -- modules are never started automatically, so a
  camera or microphone cannot turn on just because a profile was selected;
* on ``user.switch`` the current per-application profile is reapplied on top,
  preserving the app-specific overrides from ``ContextProfiles``;
* ``clear()`` and the dashboard's "delete all local data" remove this file too.

Bus topics::

    user.switch       {"name"}                 -> activate a saved person
    user.save         {"name", "modules"?}     -> snapshot current settings
    user.delete       {"name"}
    user.load_bundle  {"users": {...}}         -> import from a bundle
    user.list         {"users": [...], "active"} -> emitted after every change
    user.state        {"name", "applied": [...], "saved"|...}
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from core.event_bus import EventBus
from core.services import SERVICES


class UserProfiles:
    """Local, named snapshots of module settings (no credentials, no sync)."""

    def __init__(self, bus: EventBus, path: str | Path = "assets/user_profiles.json") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        data = self._load()
        self.users: Dict[str, Dict[str, Any]] = data["users"]
        self.active: str = data["active"] if data["active"] in data["users"] else ""
        self._unsubscribe = (
            bus.subscribe("user.switch", self._on_switch),
            bus.subscribe("user.save", self._on_save),
            bus.subscribe("user.delete", self._on_delete),
            bus.subscribe("user.load_bundle", self._on_load_bundle),
        )
        self.publish_list()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    @staticmethod
    def _key(name: str) -> str:
        return re.sub(r"\s+", " ", str(name or "")).strip().casefold()

    def _load(self) -> Dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                users = {
                    self._key(name): {
                        "name": str(entry.get("name") or name),
                        "modules": {
                            str(module_id): dict(values)
                            for module_id, values in dict(entry.get("modules", {})).items()
                            if isinstance(values, dict)
                        },
                    }
                    for name, entry in data.get("users", {}).items()
                    if isinstance(entry, dict)
                }
                return {"users": users, "active": self._key(data.get("active", ""))}
        except (OSError, ValueError, TypeError):
            pass
        return {"users": {}, "active": ""}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({"active": self.active, "users": self.users}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            self.bus.warning("User profiles", f"Could not save profiles: {exc}")

    def list_payload(self) -> Dict[str, Any]:
        items = [
            {"id": key, "name": str(entry.get("name") or key)}
            for key, entry in sorted(self.users.items())
        ]
        return {"users": items, "active": self.active}

    def publish_list(self) -> None:
        self.bus.publish("user.list", self.list_payload())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def names(self) -> List[str]:
        return [str(entry.get("name") or key) for key, entry in sorted(self.users.items())]

    def next_name(self) -> str:
        """Display name after the active person; wraps to the first one.

        Used by the global "next person" hotkey and by voice users who cannot
        browse a combo box.  Empty string means there is nobody to switch to.
        """

        names = self.names()
        if not names:
            return ""
        current = str(self.users.get(self.active, {}).get("name") or "")
        if current not in names:
            return names[0]
        return names[(names.index(current) + 1) % len(names)]

    def status(self) -> Dict[str, Any]:
        entry = self.users.get(self.active, {})
        return {
            "active": str(entry.get("name") or self.active),
            "users": self.names(),
            "count": len(self.users),
        }

    def snapshot(self, name: str, module_ids: Optional[Iterable[str]] = None) -> str:
        """Remember current settings of modules for ``name``; returns the key."""

        key = self._key(name)
        if not key:
            return ""
        registry = SERVICES.get("modules", {}) or {}
        ids = list(module_ids) if module_ids else list(registry)
        settings: Dict[str, Dict[str, Any]] = {}
        for module_id in ids:
            module = registry.get(str(module_id)) if isinstance(registry, dict) else None
            if module is None or not hasattr(module, "effective_settings"):
                continue
            values = dict(module.effective_settings())
            values.pop("enabled", None)  # never auto-start a device via a profile
            settings[str(module_id)] = values
        self.users[key] = {"name": str(name).strip(), "modules": settings}
        self.save()
        self.publish_list()
        self.bus.publish(
            "user.state", {"name": str(name).strip(), "saved": True, "applied": list(settings)}
        )
        return key

    def switch(self, name: str) -> bool:
        """Apply a person's settings without starting or stopping any module."""

        key = self._key(name)
        if key not in self.users:
            self.bus.warning("User profiles", f"No profile named '{name}'")
            return False
        self.active = key
        self.save()
        applied: List[str] = []
        for module_id, settings in self.users[key].get("modules", {}).items():
            self.bus.publish(
                "module.configure", {"module": str(module_id), "settings": dict(settings)}
            )
            applied.append(str(module_id))
        # Per-app overrides win over the person's defaults, exactly as they do
        # after a window switch.  Call the service directly: publishing
        # "app.focused" here could accidentally fire an app-triggered routine.
        context = SERVICES.get("context_profiles")
        if context is not None and getattr(context, "current_app", ""):
            try:
                context.apply(context.current_app)
            except Exception as exc:  # pragma: no cover - defensive boundary
                self.bus.warning("User profiles", f"Per-app profile failed: {exc}")
        label = str(self.users[key].get("name") or key)
        self.publish_list()
        self.bus.publish("user.state", {"name": label, "applied": applied})
        self.bus.publish("reader.say", {"text": f"Profile {label} active."})
        return True

    def delete(self, name: str) -> bool:
        key = self._key(name)
        if key not in self.users:
            return False
        del self.users[key]
        if self.active == key:
            self.active = ""
        self.save()
        self.publish_list()
        return True

    def clear(self) -> None:
        """Privacy reset: forget every person and the active selection."""

        self.users.clear()
        self.active = ""
        self.save()
        self.publish_list()

    def load_bundle(self, payload: Dict[str, Any]) -> int:
        incoming = payload.get("users", payload) if isinstance(payload, dict) else payload
        if not isinstance(incoming, dict):
            return 0
        count = 0
        for name, entry in incoming.items():
            if not isinstance(entry, dict):
                continue
            modules = entry.get("modules", {})
            self.users[self._key(name)] = {
                "name": str(entry.get("name") or name),
                "modules": {
                    str(module_id): dict(values)
                    for module_id, values in dict(modules).items()
                    if isinstance(values, dict)
                },
            }
            count += 1
        self.save()
        self.publish_list()
        return count

    # ------------------------------------------------------------------
    # Bus handlers
    # ------------------------------------------------------------------
    def _on_switch(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self.switch(str(name))

    def _on_save(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else ""
        ids = payload.get("modules") if isinstance(payload, dict) else None
        # "sačuvaj profil" without a name saves over the active person; this is
        # the voice-only path (the GUI always sends an explicit name).
        if not str(name).strip() and self.active:
            name = str(self.users[self.active].get("name") or self.active)
        if not str(name).strip():
            self.bus.publish("reader.say", {"text": "Recite ime profila prije snimanja."})
            return
        self.snapshot(str(name), ids)

    def _on_delete(self, topic: str, payload: Any) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self.delete(str(name))

    def _on_load_bundle(self, topic: str, payload: Any) -> None:
        self.load_bundle(payload if isinstance(payload, dict) else {})

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
