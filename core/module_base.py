"""The contract every accessibility adapter must implement.

New tools are integrated by subclassing :class:`ModuleBase` and registering a
factory in ``modules/registry.py`` (or via the ``accessibility_dashboard.modules``
setuptools entry-point group).  The dashboard only ever calls ``start()``,
``stop()`` and ``configure()`` on the abstract type, so an adapter can be
replaced without touching the GUI -- that is the essence of the Modular Bridge
pattern requested for this project.

Conceptual lineage:
    * Module lifecycle mirrors NVDA's "driver"/Orca's "script" activation.
    * Event reporting follows Talon's idea of a small, composable action bus.
"""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

from core.event_bus import EventBus


class ModuleState(str, Enum):
    """Lifecycle states shared by the manager and every panel in the GUI."""

    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


@dataclass
class ModuleStatus:
    module_id: str
    state: ModuleState
    message: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["state"] = self.state.value
        return data


class ModuleBase(ABC):
    """Abstract adapter base class.

    Subclasses **must** implement the three methods below.  Helpers in this
    class only provide bookkeeping (state, errors, settings) so each adapter
    can focus on its own open-source engine: MediaPipe, Vosk, UIA, etc.

    An adapter must never import PyQt6/PySide6.  Report progress through
    ``self.emit()`` and errors through ``self.report_error()``.
    """

    #: Stable identifier used in config.json, hotkeys and bus topics.
    module_id: str = "base"
    #: Human-readable name shown in the sidebar.
    display_name: str = "Base module"
    #: Short explanation shown in the dashboard.
    description: str = ""
    #: Semver-ish version of the adapter.
    version: str = "1.0.0"
    #: Optional capability tags, e.g. ("vision", "mouse", "click").
    #: Kept uppercase so ``capabilities()`` can be a query method -- the Health
    #: panel uses it to tell the user what each adapter can actually do.
    CAPABILITIES: tuple[str, ...] = ()

    def __init__(self, bus: EventBus, config: Optional[Dict[str, Any]] = None) -> None:
        self.bus = bus
        self.settings: Dict[str, Any] = dict(config or {})
        self.state: ModuleState = ModuleState.STOPPED
        self.last_error: Optional[str] = None
        self.log = logging.getLogger(f"accessibility.{self.module_id}")
        self._lock = threading.RLock()
        self._enabled = bool(self.settings.get("enabled", False))

    # ------------------------------------------------------------------
    # Required adapter API
    # ------------------------------------------------------------------
    @abstractmethod
    def start(self) -> None:
        """Acquire resources and begin producing events.  Must be idempotent."""

    @abstractmethod
    def stop(self) -> None:
        """Release every resource; must be safe to call when never started."""

    @abstractmethod
    def configure(self, settings: Dict[str, Any]) -> None:
        """Merge new settings.  Adapters should apply live changes when possible."""

    # ------------------------------------------------------------------
    # Bookkeeping helpers
    # ------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        with self._lock:
            return self.state in (ModuleState.STARTING, ModuleState.RUNNING)

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = bool(value)
        self.settings["enabled"] = self._enabled

    def capabilities(self) -> tuple[str, ...]:
        """Tags describing what this adapter can do (used by the Health panel)."""

        return tuple(self.CAPABILITIES)

    def health(self) -> Dict[str, Any]:
        """Self-report for the Health panel; adapters may add details.

        Defaults to a lifecycle-based answer so external plugins do not have to
        implement anything beyond the three abstract methods.
        """

        return {
            "healthy": self.state not in (ModuleState.ERROR, ModuleState.STOPPED),
            "details": self.last_error or f"State: {self.state.value}",
            "capabilities": list(self.capabilities()),
        }

    def default_settings(self) -> Dict[str, Any]:
        """Override in adapters to expose defaults to the configuration UI."""

        return {}

    def effective_settings(self) -> Dict[str, Any]:
        """Defaults overlaid with user values -- handy for building panels."""

        merged = self.default_settings()
        merged.update(self.settings)
        return merged

    def set_state(self, state: ModuleState, message: str = "", **details: Any) -> None:
        with self._lock:
            self.state = state
            if message:
                self.log.info("%s", message)
        self.bus.publish(
            "module.status",
            {"module": self.module_id, "state": state.value, "message": message, **details},
        )

    def emit(self, topic: str, payload: Any = None) -> None:
        """Publish an adapter event (delegates to the shared bus)."""

        self.bus.publish(topic, payload)

    def report_error(self, message: str, exception: BaseException | None = None) -> None:
        with self._lock:
            self.last_error = message
            self.state = ModuleState.ERROR
        self.log.error("%s", message, exc_info=exception is not None)
        self.bus.error(self.display_name, message, exception)
        self.bus.publish(
            "module.status",
            {"module": self.module_id, "state": ModuleState.ERROR, "message": message},
        )

    def clear_error(self) -> None:
        with self._lock:
            self.last_error = None

    def status(self) -> ModuleStatus:
        with self._lock:
            return ModuleStatus(self.module_id, self.state, self.last_error or "")

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<{type(self).__name__} id={self.module_id} state={self.state.value}>"
