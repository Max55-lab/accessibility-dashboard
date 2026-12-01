"""Explicit, opt-in OS autostart for the dashboard.

Nothing here runs on import.  ``apply(True, ...)`` is called only after the user
saves the new setting in Settings.  The module writes the smallest possible
entry for the current platform and returns a human-readable status so the GUI
can explain unsupported systems instead of failing silently.

Platforms
---------
* Windows: ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``
* Linux:   ``~/.config/autostart/<id>.desktop`` (XDG)
* macOS:   ``~/Library/LaunchAgents/<id>.plist`` (launchd, active at next login)

The launch command always points at this checkout's ``main.py``; no external
application is started by the autostart entry itself.
"""

from __future__ import annotations

import plistlib
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional, Tuple

APP_NAME = "Accessibility Dashboard"
APP_ID = "accessibility-dashboard"

Result = Tuple[bool, str]


def _slug(name: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", str(name or "").casefold()).strip("-")
    return value or APP_ID


def _executable() -> Path:
    executable = Path(sys.executable)
    if sys.platform == "win32" and executable.name.casefold() == "python.exe":
        windowed = executable.with_name("pythonw.exe")
        if windowed.is_file():
            return windowed
    return executable


def _arguments() -> list[str]:
    """Command parts; quoting is applied per platform."""

    script = Path(__file__).resolve().parents[1] / "main.py"
    return [str(_executable()), str(script)]


def _command(platform_name: str) -> str:
    if platform_name.startswith("win"):
        return subprocess.list2cmdline(_arguments())
    return shlex.join(_arguments())


def _xdg_path(home: Optional[Path], name: str) -> Path:
    base = Path(home) if home is not None else Path.home()
    return base / ".config" / "autostart" / f"{_slug(name)}.desktop"


def _launchd_path(home: Optional[Path], name: str) -> Path:
    base = Path(home) if home is not None else Path.home()
    return base / "Library" / "LaunchAgents" / f"{_slug(name)}.plist"


def _windows(
    enabled: bool, name: str, command: str, registry: Any = None
) -> Result:
    try:
        module = registry
        if module is None:
            import winreg as module  # type: ignore[no-redef]
        root = module.HKEY_CURRENT_USER
        subkey = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with module.CreateKey(root, subkey) as handle:
            if enabled:
                module.SetValueEx(handle, name, 0, module.REG_SZ, command)
            else:
                try:
                    module.DeleteValue(handle, name)
                except FileNotFoundError:
                    pass
    except (ImportError, OSError) as exc:
        return False, f"Autostart nije moguće upisati u Windows registar: {exc}"
    return True, (
        f"Autostart je uključen za {name}."
        if enabled else f"Autostart je isključen za {name}."
    )


def _xdg(enabled: bool, name: str, command: str, home: Optional[Path]) -> Result:
    path = _xdg_path(home, name)
    try:
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Version=1.0\n"
                f"Name={name}\n"
                f"Exec={command}\n"
                "Hidden=false\n"
                "NoDisplay=false\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        elif path.exists():
            path.unlink()
    except OSError as exc:
        return False, f"Autostart nije moguće upisati u {path}: {exc}"
    return True, (
        f"Autostart je uključen za {name}."
        if enabled else f"Autostart je isključen za {name}."
    )


def _launchd(enabled: bool, name: str, home: Optional[Path]) -> Result:
    path = _launchd_path(home, name)
    try:
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "Label": _slug(name),
                "ProgramArguments": _arguments(),
                "RunAtLoad": True,
            }
            path.write_bytes(plistlib.dumps(payload))
        elif path.exists():
            path.unlink()
    except (OSError, TypeError, ValueError) as exc:
        return False, f"Autostart nije moguće upisati u {path}: {exc}"
    return True, (
        f"Autostart je uključen za {name} (aktivno od sljedeće prijave)."
        if enabled else f"Autostart je isključen za {name}."
    )


def supported(platform_name: Optional[str] = None) -> bool:
    current = platform_name or sys.platform
    return current.startswith("win") or current.startswith("linux") or current == "darwin"


def apply(
    enabled: bool,
    name: str = APP_NAME,
    *,
    platform_name: Optional[str] = None,
    home: Optional[Path] = None,
    registry: Any = None,
) -> Result:
    """Create or remove the OS autostart entry; never raises."""

    current = platform_name or sys.platform
    if not supported(current):
        return False, f"Autostart nije podržan na platformi {current}."
    if current.startswith("win"):
        return _windows(bool(enabled), name, _command(current), registry)
    if current == "darwin":
        return _launchd(bool(enabled), name, home)
    return _xdg(bool(enabled), name, _command(current), home)


def is_enabled(
    name: str = APP_NAME,
    *,
    platform_name: Optional[str] = None,
    home: Optional[Path] = None,
    registry: Any = None,
) -> bool:
    """Best-effort check used by the GUI and by tests."""

    current = platform_name or sys.platform
    try:
        if current.startswith("win"):
            module = registry
            if module is None:
                import winreg as module  # type: ignore[no-redef]
            with module.OpenKey(
                module.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                module.KEY_READ,
            ) as handle:
                module.QueryValueEx(handle, name)
            return True
        if current == "darwin":
            return _launchd_path(home, name).is_file()
        if current.startswith("linux"):
            return _xdg_path(home, name).is_file()
    except (ImportError, OSError):
        return False
    return False


def enable(**kwargs: Any) -> Result:
    """Convenience wrapper for an explicit opt-in."""

    return apply(True, **kwargs)


def disable(**kwargs: Any) -> Result:
    """Convenience wrapper for an explicit opt-out."""

    return apply(False, **kwargs)
