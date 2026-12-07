from __future__ import annotations
from dataclasses import dataclass
from typing import Any, List, Tuple


@dataclass
class AccessibleControl:
    label: str
    role: str
    handle: Any
    enabled: bool = True
    meta: dict | None = None


@dataclass
class WindowRef:
    title: str
    handle: Any


class PlatformAdapter:
    platform_name = "Unknown"

    def availability(self) -> Tuple[bool, str]:
        return False, "No adapter is available."

    def get_controls(self) -> List[AccessibleControl]:
        raise NotImplementedError

    def activate(self, control: AccessibleControl) -> None:
        raise NotImplementedError

    def focus(self, control: AccessibleControl) -> None:
        raise NotImplementedError

    def list_windows(self) -> List[WindowRef]:
        """Open windows of other applications. Empty when unsupported."""
        return []

    def activate_window(self, window: WindowRef) -> None:
        raise NotImplementedError("This platform cannot switch windows yet.")

    def open_accessibility_settings(self) -> Tuple[bool, str]:
        return False, "Open your operating system's Accessibility settings manually."
