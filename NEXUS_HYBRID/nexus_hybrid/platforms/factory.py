from __future__ import annotations
import platform
from .base import PlatformAdapter
from .windows import WindowsAdapter
from .linux import LinuxAdapter
from .macos import MacOSAdapter


def create_adapter() -> PlatformAdapter | None:
    system = platform.system()
    if system == "Windows":
        return WindowsAdapter()
    if system == "Linux":
        return LinuxAdapter()
    if system == "Darwin":
        return MacOSAdapter()
    return None
