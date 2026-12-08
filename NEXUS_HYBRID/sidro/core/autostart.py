"""Start SIDRO automatically when the person signs in.

A blind user should not have to find an icon before the global keys work.
The helpers stay available from login until the app is closed. Switching this
on or off is always a click in Display & comfort; nothing is written here
until the person asks for it.
"""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

APP_NAME = "SIDRO"
APP_ID = "com.nexus.hybrid"
LINUX_DESKTOP = "nexus-hybrid.desktop"


def app_directory() -> Path:
    return Path(__file__).resolve().parents[2]


def startup_command() -> List[str]:
    """The command that starts this copy of the app."""
    if getattr(sys, "frozen", False):  # PyInstaller build
        return [sys.executable]
    app = app_directory() / "app.py"
    python = Path(sys.executable)
    if sys.platform == "win32":
        windowless = python.with_name("pythonw.exe")
        if windowless.exists():
            python = windowless
    return [str(python), str(app)]


def _windows_command() -> str:
    return subprocess.list2cmdline(startup_command())


def _linux_desktop_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "autostart" / LINUX_DESKTOP


def _macos_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"


def is_enabled() -> bool:
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_READ,
            ) as key:
                value, _kind = winreg.QueryValueEx(key, APP_NAME)
                return bool(value)
        if sys.platform == "darwin":
            return _macos_plist_path().exists()
        return _linux_desktop_path().exists()
    except Exception:
        return False


def enable() -> Tuple[bool, str]:
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _windows_command())
            return True, "SIDRO will start when you sign in."
        if sys.platform == "darwin":
            path = _macos_plist_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "Label": APP_ID,
                "ProgramArguments": startup_command(),
                "RunAtLoad": True,
            }
            with path.open("wb") as handle:
                plistlib.dump(payload, handle)
            return True, f"Login item written to {path}."
        path = _linux_desktop_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        command = " ".join(subprocess.list2cmdline([part]) for part in startup_command())
        path.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={APP_NAME}\n"
            f"Exec={command}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
        return True, f"Autostart entry written to {path}."
    except Exception as exc:
        return False, f"Could not change autostart: {exc}"


def disable() -> Tuple[bool, str]:
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
            return True, "SIDRO will not start automatically."
        if sys.platform == "darwin":
            path = _macos_plist_path()
            if path.exists():
                path.unlink()
            return True, "Login item removed."
        path = _linux_desktop_path()
        if path.exists():
            path.unlink()
        return True, "Autostart entry removed."
    except Exception as exc:
        return False, f"Could not change autostart: {exc}"


def set_enabled(enabled: bool) -> Tuple[bool, str]:
    return enable() if enabled else disable()


def status_text() -> str:
    return "on" if is_enabled() else "off"
