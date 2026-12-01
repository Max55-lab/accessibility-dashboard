"""AppBridge -- discovers every installed application and controls its window.

This adapter is what makes the dashboard application-agnostic.  It owns no list
of "supported programs": it scans the operating system, publishes the result on
the event bus and answers ``app.launch`` / ``app.focus`` requests coming from
Voice Control, Eye Tracking, Switch Access or the GUI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from core.module_base import ModuleBase

from .discovery import (
    DiscoveredApp,
    focus_app,
    launch_app,
    load_cache,
    resolve_app,
    save_cache,
    scan_installed_apps,
)

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "scan_on_start": True,
    "cache_path": "assets/apps.json",
    "auto_focus_after_launch": True,
}


class AppBridge(ModuleBase):
    """OS-wide application inventory and window-focus bridge."""

    module_id = "app_bridge"
    display_name = "Application Bridge"
    description = (
        "Scans all installed apps (Windows registry/Start Menu, macOS bundles, "
        "Linux .desktop files) and opens or focuses them on request."
    )
    CAPABILITIES = ("apps", "launch", "focus", "discovery")

    def __init__(self, bus: Any, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(bus, config)
        self._apps: List[DiscoveredApp] = []
        self._unsubscribe = (
            bus.subscribe("app.launch", self._on_launch),
            bus.subscribe("app.focus", self._on_focus),
            bus.subscribe("app.rescan", self._on_rescan),
            bus.subscribe("action.request", self._on_action_request),
        )

    # ------------------------------------------------------------------
    # ModuleBase API
    # ------------------------------------------------------------------
    def default_settings(self) -> Dict[str, Any]:
        return dict(DEFAULTS)

    def start(self) -> None:
        cache_path = self._cache_path()
        self._apps = load_cache(cache_path)
        if self.effective_settings().get("scan_on_start", True) or not self._apps:
            self.rescan(announce=False)
        self.set_state_message(f"{len(self._apps)} applications available")
        self.log.info("Application bridge ready with %s apps", len(self._apps))

    def stop(self) -> None:
        try:
            save_cache(self._cache_path(), self._apps)
        except OSError as exc:
            self.bus.warning("Application Bridge", f"Could not save app cache: {exc}")

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        self.emit("app.settings", {"settings": self.effective_settings()})

    def set_state_message(self, message: str) -> None:
        """Publish a human-readable detail without changing lifecycle state."""

        self.bus.publish("app.status", {"message": message, "count": len(self._apps)})

    def health(self) -> Dict[str, Any]:
        return {
            "healthy": bool(self._apps),
            "details": f"{len(self._apps)} applications in inventory",
            "capabilities": list(self.capabilities()),
        }

    # ------------------------------------------------------------------
    # Inventory
    # ------------------------------------------------------------------
    def _cache_path(self) -> Path:
        configured = str(self.effective_settings().get("cache_path") or "")
        path = Path(configured).expanduser() if configured else Path("assets/apps.json")
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    def apps(self) -> List[DiscoveredApp]:
        return list(self._apps)

    def app_dicts(self) -> List[Dict[str, Any]]:
        return [app.to_dict() for app in self._apps]

    def rescan(self, announce: bool = True) -> List[Dict[str, Any]]:
        try:
            self._apps = scan_installed_apps()
            save_cache(self._cache_path(), self._apps)
        except Exception as exc:
            self.bus.error("Application Bridge", f"Application scan failed: {exc}", exc)
            return self.app_dicts()
        payload = {"count": len(self._apps), "apps": self.app_dicts()}
        self.emit("app.inventory", payload)
        if announce:
            self.bus.publish(
                "reader.say", {"text": f"Application list refreshed: {len(self._apps)} programs."}
            )
        return payload["apps"]

    def find(self, name: str) -> Optional[DiscoveredApp]:
        return resolve_app(name, self._apps)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def launch(self, target: str | DiscoveredApp = "") -> bool:
        app = target if isinstance(target, DiscoveredApp) else self.find(str(target))
        # A URL or an executable name may be spoken even when it is not in the
        # inventory; allow it as a fallback so "open https://..." still works.
        command: Any = app if app is not None else str(target)
        ok, detail = launch_app(command)
        if ok:
            self.emit("app.launched", {"name": getattr(app, "name", str(target)), "detail": detail})
            self.bus.publish("reader.say", {"text": detail})
            if app is not None and self.effective_settings().get("auto_focus_after_launch", True):
                self.focus(app.name)
        else:
            self.bus.error("Application Bridge", detail)
        return ok

    def focus(self, target: str) -> bool:
        ok, detail = focus_app(target)
        if ok:
            self.emit("app.focused", {"name": target, "detail": detail})
            self.bus.publish("reader.say", {"text": detail})
        else:
            self.bus.warning("Application Bridge", detail)
        return ok

    # ------------------------------------------------------------------
    # Bus handlers
    # ------------------------------------------------------------------
    def _on_launch(self, topic: str, payload: Any) -> None:
        target = payload.get("target", "") if isinstance(payload, dict) else str(payload or "")
        self.launch(target)

    def _on_focus(self, topic: str, payload: Any) -> None:
        target = payload.get("target", "") if isinstance(payload, dict) else str(payload or "")
        self.focus(target)

    def _on_rescan(self, topic: str, payload: Any) -> None:
        self.rescan()

    def _on_action_request(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        name = str(payload.get("name", ""))
        args = payload.get("args", ()) or ()
        target = str(args[0]) if args else ""
        if name in ("open", "launch"):
            self.launch(target)
        elif name in ("focus", "switch_app"):
            self.focus(target)
        elif name in ("rescan", "refresh_apps"):
            self.rescan()

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
