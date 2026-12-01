"""Plugin discovery for the Modular Bridge.

Built-in adapters are declared as lazy ``module_path:ClassName`` strings, so
merely importing this file never pulls in OpenCV, MediaPipe or Vosk.  External
packages can add adapters with a setuptools entry point::

    [project.entry-points."accessibility_dashboard.modules"]
    gaze_pwner = my_package.adapter:GazePwnerAdapter

The factory is called as ``factory(bus, config_dict)``.
"""

from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from core.module_base import ModuleBase

logger = logging.getLogger(__name__)

ENTRY_POINT_GROUP = "accessibility_dashboard.modules"


@dataclass
class ModuleSpec:
    module_id: str
    display_name: str
    description: str
    factory: Callable[..., ModuleBase]
    builtin: bool = True


_BUILTINS: tuple[tuple[str, str, str, str], ...] = (
    (
        "eye",
        "Eye Tracking",
        "MediaPipe iris tracking with gaze gestures, dwell/blink click and a 5-point wizard.",
        "modules.eye_tracker.adapter:EyeTracker",
    ),
    (
        "voice",
        "Voice Control",
        "Offline Vosk speech recognition with customisable regex commands.",
        "modules.voice_control.adapter:VoiceControl",
    ),
    (
        "reader",
        "Screen Reader",
        "Native OS accessibility tree (UIA / AT-SPI / AX) with text-to-speech and hover read.",
        "modules.screen_reader.adapter:ScreenReader",
    ),
    (
        "switch",
        "Switch Access",
        "Linear scanning with a single physical switch or the spacebar.",
        "modules.switch_access.adapter:SwitchAccess",
    ),
    (
        "app_bridge",
        "Application Bridge",
        "Discovers every installed program and opens/focuses it without a hardcoded app list.",
        "modules.app_bridge.adapter:AppBridge",
    ),
    (
        "app_control",
        "App Controls",
        "Reads and activates the controls of the active window (any application).",
        "modules.app_control.adapter:AppControl",
    ),
)


def _load_symbol(dotted: str) -> Callable[..., ModuleBase]:
    module_path, _, class_name = dotted.partition(":")
    if not module_path or not class_name:
        raise ValueError(f"Invalid adapter path: {dotted!r} (expected 'module:Class')")
    module = importlib.import_module(module_path)
    return getattr(module, class_name)


def _entry_points() -> list[Any]:
    """Python 3.10+/3.12+ compatible entry-point lookup."""

    try:
        from importlib.metadata import entry_points

        eps = entry_points()
        if hasattr(eps, "select"):
            return list(eps.select(group=ENTRY_POINT_GROUP))
        return list(eps.get(ENTRY_POINT_GROUP, []))
    except Exception as exc:  # pragma: no cover - depends on packaging env
        logger.debug("Entry point discovery skipped: %s", exc)
        return []


def discover_specs() -> Dict[str, ModuleSpec]:
    """Return every available module spec, built-ins plus installed plugins."""

    specs: Dict[str, ModuleSpec] = {}
    for module_id, display_name, description, dotted in _BUILTINS:
        try:
            factory = _load_symbol(dotted)
            specs[module_id] = ModuleSpec(module_id, display_name, description, factory, True)
        except Exception as exc:
            logger.exception("Built-in adapter %s failed to import", module_id)
            # Keep a placeholder so the dashboard can display the failure.
            specs[module_id] = ModuleSpec(
                module_id,
                display_name,
                f"{description} [UNAVAILABLE: {exc}]",
                lambda bus, cfg, _id=module_id, _d=dotted: _broken_factory(_id, _d, bus, cfg),
                True,
            )

    for ep in _entry_points():
        module_id = getattr(ep, "name", None)
        if not module_id or module_id in specs:
            continue
        try:
            factory = ep.load()
            specs[module_id] = ModuleSpec(
                module_id,
                getattr(factory, "display_name", module_id.title()),
                getattr(factory, "description", "External plugin adapter."),
                factory,
                False,
            )
            logger.info("Loaded external accessibility module %s", module_id)
        except Exception as exc:
            logger.warning("Could not load plugin %s: %s", module_id, exc)
    return specs


def _broken_factory(module_id: str, dotted: str, bus: Any, config: Any) -> ModuleBase:
    """Fallback instance that reports a clear error instead of crashing startup."""

    from core.errors import DependencyMissingError
    from core.module_base import ModuleBase

    class BrokenModule(ModuleBase):
        module_id = module_id
        display_name = module_id.title()
        description = f"Failed to import {dotted}"

        def start(self) -> None:
            raise DependencyMissingError(
                dotted, "Install the adapter's dependencies and restart the dashboard."
            )

        def stop(self) -> None:
            return None

        def configure(self, settings: Dict[str, Any]) -> None:
            self.settings.update(settings)

    return BrokenModule(bus, config)


def factories_from_specs(specs: Dict[str, ModuleSpec]) -> Dict[str, Callable[..., ModuleBase]]:
    return {module_id: spec.factory for module_id, spec in specs.items()}
