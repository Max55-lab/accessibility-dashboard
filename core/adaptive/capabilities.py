"""Capability discovery and truthful availability reporting.

A module being installed is not proof that its feature works.  This registry
keeps runtime support, permission state and verification status separate.
"""

from __future__ import annotations

import platform as host_platform
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Iterable, Optional


class CapabilityState(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    PERMISSION_REQUIRED = "permission_required"
    UNSUPPORTED = "unsupported"
    DEGRADED = "degraded"
    NOT_TESTED = "not_tested"


@dataclass
class Capability:
    capability_id: str
    platform: str
    state: CapabilityState = CapabilityState.NOT_TESTED
    requires_permission: bool = False
    permission_granted: Optional[bool] = None
    limitations: list[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)
    checked_at: str = ""

    def __post_init__(self) -> None:
        self.capability_id = str(self.capability_id).strip()
        self.platform = str(self.platform).strip().lower()
        if not self.capability_id:
            raise ValueError("capability_id must not be empty")
        if not isinstance(self.state, CapabilityState):
            self.state = CapabilityState(str(self.state))
        self.limitations = [str(item) for item in self.limitations]
        if not self.checked_at:
            self.checked_at = datetime.now(timezone.utc).isoformat()

    @property
    def usable(self) -> bool:
        if self.state is not CapabilityState.AVAILABLE:
            return False
        if self.requires_permission and self.permission_granted is not True:
            return False
        return True

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["state"] = self.state.value
        data["usable"] = self.usable
        return data


class CapabilityRegistry:
    """Thread-safe in-memory registry with optional EventBus notifications."""

    def __init__(self, bus: Any = None, current_platform: Optional[str] = None) -> None:
        self.bus = bus
        self.current_platform = (current_platform or host_platform.system()).lower()
        self._items: Dict[str, Capability] = {}
        self._lock = threading.RLock()
        self._unsubscribe = ()
        if self.bus is not None:
            self._unsubscribe = (
                self.bus.subscribe("capability.register", self._on_register),
                self.bus.subscribe("capability.update", self._on_update),
            )

    def register(self, capability: Capability | Dict[str, Any]) -> Capability:
        item = capability if isinstance(capability, Capability) else Capability(**capability)
        with self._lock:
            self._items[item.capability_id] = item
        self._publish(item)
        return item

    def update(self, capability_id: str, **changes: Any) -> Capability:
        with self._lock:
            current = self._items.get(str(capability_id))
            if current is None:
                raise KeyError(f"Unknown capability: {capability_id}")
            data = current.to_dict()
            data.pop("usable", None)
            data.update(changes)
            data["checked_at"] = datetime.now(timezone.utc).isoformat()
            updated = Capability(**data)
            self._items[updated.capability_id] = updated
        self._publish(updated)
        return updated

    def get(self, capability_id: str) -> Optional[Capability]:
        with self._lock:
            return self._items.get(str(capability_id))

    def is_usable(self, capability_id: str) -> bool:
        item = self.get(capability_id)
        return bool(item and item.usable)

    def list(self, platform_name: Optional[str] = None) -> list[Dict[str, Any]]:
        with self._lock:
            items = list(self._items.values())
        if platform_name:
            target = platform_name.lower()
            items = [item for item in items if item.platform in (target, "all")]
        return [item.to_dict() for item in sorted(items, key=lambda value: value.capability_id)]

    def seed_platform_baseline(self) -> None:
        """Register capabilities as unverified; this does not probe or request access."""
        names = (
            ("accessibility.tree", True),
            ("input.global", True),
            ("camera.capture", True),
            ("microphone.capture", True),
            ("screen.capture", True),
            ("ocr.local", False),
            ("keyboard.standard", False),
        )
        for capability_id, permission in names:
            if self.get(capability_id) is None:
                self.register(
                    Capability(
                        capability_id=capability_id,
                        platform=self.current_platform,
                        state=CapabilityState.NOT_TESTED,
                        requires_permission=permission,
                        permission_granted=None if permission else None,
                        limitations=["Runtime validation has not been performed."],
                    )
                )

    def _publish(self, item: Capability) -> None:
        if self.bus is not None:
            self.bus.publish("capability.changed", item.to_dict())

    def _on_register(self, topic: str, payload: Any) -> None:
        try:
            self.register(payload)
        except Exception as exc:
            if self.bus is not None:
                self.bus.warning("CapabilityRegistry", f"Invalid capability declaration: {exc}")

    def _on_update(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        capability_id = payload.get("capability_id")
        changes = {key: value for key, value in payload.items() if key != "capability_id"}
        try:
            self.update(str(capability_id), **changes)
        except Exception as exc:
            if self.bus is not None:
                self.bus.warning("CapabilityRegistry", f"Could not update capability: {exc}")

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
