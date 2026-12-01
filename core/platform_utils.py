"""Small cross-platform helpers shared by adapters and the GUI."""

from __future__ import annotations

import platform
from typing import Tuple


def platform_name() -> str:
    """Return 'Windows', 'Darwin' or 'Linux'."""

    return platform.system()


def screen_size() -> Tuple[int, int]:
    """Return the primary screen size in pixels.

    Prefers Qt (already a dependency of the GUI and DPI-aware), with ctypes
    fallbacks for worker-only contexts such as unit tests.
    """

    try:
        from PyQt6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is not None:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                rect = screen.availableGeometry()
                return max(1, rect.width()), max(1, rect.height())
    except Exception:
        pass
    try:
        if platform_name() == "Windows":
            import ctypes

            user32 = ctypes.windll.user32
            user32.SetProcessDPIAware()
            return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
        if platform_name() == "Darwin":
            import subprocess

            out = subprocess.check_output(
                ["system_profiler", "SPDisplaysDataType"], text=True, timeout=3
            )
            import re

            match = re.search(r"Resolution:\s*(\d+)\s*x\s*(\d+)", out)
            if match:
                return int(match.group(1)), int(match.group(2))
        if platform_name() == "Linux":
            import subprocess

            out = subprocess.check_output(["xrandr", "--current"], text=True, timeout=3)
            import re

            match = re.search(r"\*\s*(\d+)x(\d+)", out)
            if match:
                return int(match.group(1)), int(match.group(2))
    except Exception:
        pass
    return 1920, 1080


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
