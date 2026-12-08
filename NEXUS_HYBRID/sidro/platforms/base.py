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
    # (x, y, width, height) on the desktop in physical pixels, when known.
    # The head tracker uses it to snap the pointer onto a control's centre.
    rect: Optional[Tuple[int, int, int, int]] = None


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
    # True where window_rect() already reports screen points, not device pixels.
    window_rect_is_logical = False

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

    def capture_window(self, window: WindowRef) -> Optional[bytes]:
        """PNG bytes for one window, when the platform has a native capture path."""
        return None

    def extra_checks(self):
        """Platform permission checks as (name, ok, detail); empty by default."""
        return []

    def remember_foreground(self) -> None:
        """Note the app the user was in, so scanning can aim at it later."""
        return None

    def front_window(self) -> Optional[WindowRef]:
        """The last app used that is not SIDRO, or None when unknown."""
        return None

    def open_accessibility_settings(self) -> Tuple[bool, str]:
        return False, "Open your operating system's Accessibility settings manually."
