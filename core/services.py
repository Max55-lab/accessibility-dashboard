"""Tiny service locator shared by adapters and the GUI.

The module lifecycle stays unchanged -- factories are still called as
``factory(bus, config)`` -- but cross-cutting services (action history, safety
guard, executor, metrics) need one shared instance so that, for example, the
Undo panel and the voice command both talk to the same history.

Registering services before ``ModuleManager`` is built keeps adapters free of
imports from ``main.py`` and avoids circular dependencies.
"""

from __future__ import annotations

import threading
from typing import Any, Dict


class ServiceRegistry:
    """Thread-safe name -> object registry with explicit registration."""

    def __init__(self) -> None:
        self._services: Dict[str, Any] = {}
        self._lock = threading.RLock()

    def register(self, name: str, service: Any) -> None:
        with self._lock:
            self._services[name] = service

    def get(self, name: str, default: Any = None) -> Any:
        with self._lock:
            return self._services.get(name, default)

    def require(self, name: str) -> Any:
        with self._lock:
            if name not in self._services:
                raise KeyError(f"Service '{name}' has not been registered")
            return self._services[name]

    def clear(self) -> None:
        with self._lock:
            self._services.clear()


#: Process-wide registry.  ``main.py`` populates it at startup.
SERVICES = ServiceRegistry()
