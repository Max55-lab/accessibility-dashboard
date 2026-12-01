"""Multi-monitor aware display geometry.

Why this exists
---------------
Gaze coordinates are normalised (0..1).  Mapping them to pixels by asking only
for the *primary* screen breaks as soon as the user has two monitors with
different resolutions or a negative virtual origin (a monitor placed left of
the primary one).  This module returns the union rectangle of every attached
screen so the eye tracker can choose between "primary only" and "whole desktop"
without knowing anything about Qt or OS APIs.

All functions are defensive: a worker thread may call them before a
``QApplication`` exists, so there is a ctypes/xrandr/system_profiler fallback.
"""

from __future__ import annotations

import platform
import subprocess
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ScreenInfo:
    """One physical monitor in virtual-desktop coordinates."""

    name: str
    x: int
    y: int
    width: int
    height: int
    primary: bool = False

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "primary": self.primary,
        }


def _qt_screens() -> List[ScreenInfo]:
    """Prefer Qt: it is already a dependency and handles DPI scaling."""

    try:
        from PyQt6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is None:
            return []
        result: List[ScreenInfo] = []
        primary = QGuiApplication.primaryScreen()
        for index, screen in enumerate(QGuiApplication.screens()):
            rect = screen.geometry()  # includes negative origins
            result.append(
                ScreenInfo(
                    name=screen.name() or f"screen-{index}",
                    x=rect.x(),
                    y=rect.y(),
                    width=max(1, rect.width()),
                    height=max(1, rect.height()),
                    primary=screen is primary,
                )
            )
        return result
    except Exception:
        return []


def _windows_screens() -> List[ScreenInfo]:
    try:
        import ctypes
        from ctypes import wintypes

        class MONITORINFOEX(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
                ("szDevice", wintypes.WCHAR * 32),
            ]

        EnumProc = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
        )
        found: List[ScreenInfo] = []

        def callback(monitor: Any, _hdc: Any, _rect: Any, _data: Any) -> bool:
            info = MONITORINFOEX()
            info.cbSize = ctypes.sizeof(MONITORINFOEX)
            if ctypes.windll.user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                rect = info.rcMonitor
                found.append(
                    ScreenInfo(
                        name=str(info.szDevice),
                        x=int(rect.left),
                        y=int(rect.top),
                        width=max(1, int(rect.right - rect.left)),
                        height=max(1, int(rect.bottom - rect.top)),
                        primary=bool(info.dwFlags & 1),  # MONITORINFOF_PRIMARY
                    )
                )
            return True

        ctypes.windll.user32.SetProcessDPIAware()
        ctypes.windll.user32.EnumDisplayMonitors(None, None, EnumProc(callback), 0)
        return found
    except Exception:
        return []


def _linux_screens() -> List[ScreenInfo]:
    try:
        out = subprocess.check_output(["xrandr", "--query"], text=True, timeout=3)
    except Exception:
        return []
    result: List[ScreenInfo] = []
    for line in out.splitlines():
        # Example: "HDMI-1 connected primary 1920x1080+0+0 ..."
        match = re.search(r"(\S+)\s+connected\s+(primary\s+)?(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", line)
        if match:
            result.append(
                ScreenInfo(
                    name=match.group(1),
                    x=int(match.group(5)),
                    y=int(match.group(6)),
                    width=int(match.group(3)),
                    height=int(match.group(4)),
                    primary=bool(match.group(2)),
                )
            )
    return result


def _mac_screens() -> List[ScreenInfo]:
    # macOS System Profiler does not expose origins; a single-screen result is
    # still useful, and Qt covers the multi-screen case when the GUI is running.
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPDisplaysDataType"], text=True, timeout=3
        )
    except Exception:
        return []
    result: List[ScreenInfo] = []
    for index, match in enumerate(re.finditer(r"Resolution:\s*(\d+)\s*x\s*(\d+)", out)):
        result.append(
            ScreenInfo(
                name=f"display-{index}",
                x=0,
                y=0,
                width=int(match.group(1)),
                height=int(match.group(2)),
                primary=index == 0,
            )
        )
    return result


def screens() -> List[ScreenInfo]:
    """Return every attached screen, or a sensible single-screen fallback."""

    found = _qt_screens()
    if not found:
        system = platform.system()
        if system == "Windows":
            found = _windows_screens()
        elif system == "Linux":
            found = _linux_screens()
        elif system == "Darwin":
            found = _mac_screens()
    if not found:
        found = [ScreenInfo("fallback", 0, 0, 1920, 1080, True)]
    return found


def virtual_screen_size() -> Tuple[int, int, int, int]:
    """Union of all monitors as ``(left, top, width, height)``."""

    all_screens = screens()
    left = min(screen.x for screen in all_screens)
    top = min(screen.y for screen in all_screens)
    right = max(screen.right for screen in all_screens)
    bottom = max(screen.bottom for screen in all_screens)
    return left, top, max(1, right - left), max(1, bottom - top)


def target_size(mode: str = "primary") -> Tuple[int, int]:
    """Size used to convert normalised gaze values into pixels.

    ``mode='virtual'`` spans all monitors; anything else uses the primary one.
    """

    all_screens = screens()
    if str(mode).lower() in ("virtual", "all", "desktop"):
        return virtual_screen_size()[2:]
    primary = next((screen for screen in all_screens if screen.primary), all_screens[0])
    return max(1, primary.width), max(1, primary.height)


def display_summary() -> Dict[str, Any]:
    """Compact information for the Health panel."""

    left, top, width, height = virtual_screen_size()
    return {
        "count": len(screens()),
        "screens": [screen.to_dict() for screen in screens()],
        "virtual": {"x": left, "y": top, "width": width, "height": height},
    }


def screen_at(x: float, y: float) -> Optional[ScreenInfo]:
    """Which monitor contains a virtual-desktop point?"""

    for screen in screens():
        if screen.x <= x < screen.right and screen.y <= y < screen.bottom:
            return screen
    return None
