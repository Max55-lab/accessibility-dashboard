"""Lifecycle manager for all registered modules.

The manager is the *hub* in the Modular Bridge architecture: it knows about
abstract ``ModuleBase`` objects, not about MediaPipe/Vosk/UIA details.  It also
listens for ``module.toggle`` events so other modules (notably VoiceControl)
can enable/disable their peers without importing them.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Iterable, List, Optional

from core.errors import AccessibilityError
from core.event_bus import EventBus
from core.module_base import ModuleBase, ModuleState

logger = logging.getLogger(__name__)


class ModuleManager:
    """Creates, starts, stops and configures module instances."""

    def __init__(self, bus: EventBus, factories: Dict[str, Callable[..., ModuleBase]]) -> None:
        self.bus = bus
        self.factories = dict(factories)
        self.modules: Dict[str, ModuleBase] = {}
        self._unsubscribe = (
            bus.subscribe("module.toggle", self._on_toggle_request),
            bus.subscribe("module.start", self._on_start_request),
            bus.subscribe("module.stop", self._on_stop_request),
            bus.subscribe("module.configure", self._on_configure_request),
        )
        self._build_all()

    # ------------------------------------------------------------------
    def _build_all(self) -> None:
        for module_id, factory in self.factories.items():
            try:
                # Config is injected per module by main.py via ``config_for``.
                self.modules[module_id] = factory(self.bus, self.config_for(module_id))
                logger.info("Loaded module %s", module_id)
            except Exception as exc:  # a broken plugin must not kill the app
                logger.exception("Failed to instantiate module %s", module_id)
                self.bus.error(module_id, f"Could not load module '{module_id}'", exc)

    #: Set by main.py before construction; returns the per-module config dict.
    config_for: Callable[[str], Dict[str, Any]] = staticmethod(lambda module_id: {})

    # ------------------------------------------------------------------
    def get(self, module_id: str) -> Optional[ModuleBase]:
        return self.modules.get(module_id)

    def all(self) -> Iterable[ModuleBase]:
        return self.modules.values()

    def ids(self) -> List[str]:
        return list(self.modules.keys())

    # ------------------------------------------------------------------
    def start_module(self, module_id: str) -> bool:
        module = self.modules.get(module_id)
        if module is None:
            self.bus.error("ModuleManager", f"Unknown module '{module_id}'")
            return False
        if module.is_running:
            return True
        module.set_state(ModuleState.STARTING, f"Starting {module.display_name}…")
        try:
            module.start()
            if module.state != ModuleState.ERROR:
                module.clear_error()
                module.set_state(ModuleState.RUNNING, f"{module.display_name} is active")
            return module.state == ModuleState.RUNNING
        except (AccessibilityError, Exception) as exc:  # adapters raise many types
            module.report_error(str(exc), exc)
            return False

    def stop_module(self, module_id: str) -> bool:
        module = self.modules.get(module_id)
        if module is None:
            return False
        module.set_state(ModuleState.STOPPING, f"Stopping {module.display_name}…")
        try:
            module.stop()
            module.set_state(ModuleState.STOPPED, f"{module.display_name} stopped")
            return True
        except Exception as exc:
            module.report_error(f"Error while stopping {module.display_name}: {exc}", exc)
            return False

    def toggle_module(self, module_id: str) -> bool:
        module = self.modules.get(module_id)
        if module is None:
            return False
        if module.is_running:
            self.stop_module(module_id)
            return False
        self.start_module(module_id)
        return module.is_running

    def configure_module(self, module_id: str, settings: Dict[str, Any]) -> None:
        module = self.modules.get(module_id)
        if module is None:
            return
        try:
            module.configure(settings)
            module.enabled = bool(settings.get("enabled", module.enabled))
        except Exception as exc:
            module.report_error(f"Invalid configuration for {module.display_name}: {exc}", exc)

    def start_enabled(self) -> None:
        """Restore modules the user left enabled in ``config.json``."""

        for module in self.modules.values():
            if module.enabled:
                self.start_module(module.module_id)

    def stop_all(self) -> None:
        for module_id in list(self.modules):
            if self.modules[module_id].is_running:
                self.stop_module(module_id)

    # ------------------------------------------------------------------
    def _on_toggle_request(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            module_id = payload.get("module")
        elif isinstance(payload, str):
            module_id = payload
        else:
            return
        if module_id:
            self.toggle_module(module_id)

    def _on_start_request(self, topic: str, payload: Any) -> None:
        """Explicit start used by routines (a toggle is not always wanted)."""

        module_id = payload.get("module") if isinstance(payload, dict) else payload
        if module_id:
            self.start_module(str(module_id))

    def _on_stop_request(self, topic: str, payload: Any) -> None:
        module_id = payload.get("module") if isinstance(payload, dict) else payload
        if module_id:
            self.stop_module(str(module_id))

    def _on_configure_request(self, topic: str, payload: Any) -> None:
        """Apply live settings from a context profile without importing it."""

        if not isinstance(payload, dict):
            return
        module_id = payload.get("module")
        settings = payload.get("settings")
        if module_id and isinstance(settings, dict):
            self.configure_module(str(module_id), settings)

    def reload_plugins(
        self, factories: Optional[Dict[str, Callable[..., ModuleBase]]] = None
    ) -> List[str]:
        """Discover adapters installed since startup and instantiate new ones.

        Existing instances are never replaced: a running camera or speech
        stream must not be interrupted by a hot-reload.  Returns the ids that
        were added so the GUI can show a clear confirmation.
        """

        if factories is None:
            from modules.registry import factories_from_specs, discover_specs

            factories = factories_from_specs(discover_specs())
        added: List[str] = []
        for module_id, factory in factories.items():
            if module_id in self.modules:
                continue
            try:
                self.modules[module_id] = factory(self.bus, self.config_for(module_id))
                added.append(module_id)
                logger.info("Hot-loaded module %s", module_id)
            except Exception as exc:  # a broken plugin must not stop the rest
                self.bus.error(module_id, f"Could not hot-load plugin '{module_id}'", exc)
        if added:
            self.bus.publish("system.plugins", {"added": added})
        return added

    def shutdown(self) -> None:
        self.stop_all()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
