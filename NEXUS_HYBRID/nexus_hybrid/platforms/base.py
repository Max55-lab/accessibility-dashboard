from __future__ import annotations
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple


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
    pid: int = 0  # 0 when the platform cannot say who owns the window
    window_id: int = 0  # native id for screen capture, when known


class PlatformAdapter:
    platform_name = "Unknown"
    # True only where the adapter can both remember another app and press its controls.
    scans_front_controls = False
    # True where the adapter can photograph one window for OCR.
    can_capture_window = False

    def availability(self) -> Tuple[bool, str]:
        return False, "No adapter is available."

    def get_controls(self, window: Optional[WindowRef] = None) -> List[AccessibleControl]:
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

    def window_rect(self, window: WindowRef) -> Optional[Tuple[int, int, int, int]]:
        """(x, y, width, height) on the desktop, for photographing just that window."""
        return None

    def remember_foreground(self) -> None:
        """Note the app the user was in, so scanning can aim at it later."""
        return None

    def front_window(self) -> Optional[WindowRef]:
        """The last app used that is not NEXUS, or None when unknown."""
        return None

    def open_accessibility_settings(self) -> Tuple[bool, str]:
        return False, "Open your operating system's Accessibility settings manually."
