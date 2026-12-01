"""Operating-system agnostic discovery, launching and focusing of applications.

The dashboard must work with programs it has never seen.  Therefore this file
does **not** contain a list of supported apps.  Instead it reads the places
where every OS registers installed software:

* Windows -- Uninstall registry keys + Start Menu ``.lnk`` shortcuts,
* macOS -- bundles in ``/Applications`` and ``~/Applications``,
* Linux -- freedesktop ``.desktop`` files.

Everything uses the Python standard library; ``wmctrl`` / ``osascript`` are
used only when present, and their absence degrades to a clear message.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shlex
import subprocess
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


@dataclass(frozen=True)
class DiscoveredApp:
    """One installed application, independent of the source OS."""

    name: str
    command: str
    location: str = ""
    source: str = "unknown"
    icon: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "command": self.command,
            "location": self.location,
            "source": self.source,
            "icon": self.icon,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DiscoveredApp":
        return cls(
            name=str(data.get("name", "")),
            command=str(data.get("command", "")),
            location=str(data.get("location", "")),
            source=str(data.get("source", "cache")),
            icon=str(data.get("icon", "")),
        )


def _clean_name(value: str) -> str:
    """Strip decorations such as ``(64-bit)`` and version noise."""

    name = re.sub(r"\s*\(.*?\)\s*", " ", str(value or ""))
    return " ".join(name.split()).strip()


def _dedupe(apps: Iterable[DiscoveredApp]) -> List[DiscoveredApp]:
    result: Dict[str, DiscoveredApp] = {}
    for app in apps:
        if not app.name or not app.command:
            continue
        key = app.name.casefold()
        if key not in result:
            result[key] = app
    return sorted(result.values(), key=lambda item: item.name.casefold())


# ----------------------------------------------------------------------
# Platform scanners
# ----------------------------------------------------------------------
def _windows_apps() -> List[DiscoveredApp]:
    apps: List[DiscoveredApp] = []
    try:
        import winreg  # type: ignore

        hives = (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        )
        for hive, path in hives:
            try:
                root = winreg.OpenKey(hive, path)
            except OSError:
                continue
            index = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, index)
                    index += 1
                except OSError:
                    break
                try:
                    key = winreg.OpenKey(root, sub)
                    name = winreg.QueryValueEx(key, "DisplayName")[0]
                    command = ""
                    for value in ("InstallLocation", "DisplayIcon"):
                        try:
                            candidate = winreg.QueryValueEx(key, value)[0]
                            if candidate:
                                command = str(candidate).split(",")[0].strip('"')
                                break
                        except OSError:
                            continue
                    cleaned = _clean_name(str(name))
                    if cleaned and command:
                        apps.append(DiscoveredApp(cleaned, command, command, "registry"))
                except OSError:
                    continue
    except Exception:
        pass  # non-Windows or restricted registry: shortcuts below still work

    folders = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("ProgramData", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    for folder in folders:
        if not folder.is_dir():
            continue
        for shortcut in folder.rglob("*.lnk"):
            # The shortcut file itself is executable through os.startfile(), so
            # we do not need to parse its binary target.
            apps.append(
                DiscoveredApp(
                    _clean_name(shortcut.stem),
                    str(shortcut),
                    str(shortcut),
                    "start-menu",
                )
            )
    return _dedupe(apps)


def _macos_apps() -> List[DiscoveredApp]:
    apps: List[DiscoveredApp] = []
    roots = [Path("/Applications"), Path.home() / "Applications"]
    for root in roots:
        if not root.is_dir():
            continue
        try:
            bundles = root.glob("*.app")
        except OSError:
            continue
        for bundle in bundles:
            apps.append(
                DiscoveredApp(
                    _clean_name(bundle.stem),
                    str(bundle),
                    str(bundle),
                    "applications-folder",
                )
            )
    return _dedupe(apps)


def _parse_desktop_file(path: Path) -> Optional[DiscoveredApp]:
    """Parse a freedesktop .desktop entry without executing any shell code."""

    name = command = icon = ""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    in_main = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_main = stripped == "[Desktop Entry]"
            continue
        if not in_main or "=" not in line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if key == "Name" and not name:
            name = _clean_name(value)
        elif key == "Exec" and not command:
            command = value.replace("%f", "").replace("%F", "").replace("%u", "").replace("%U", "").strip()
        elif key == "Icon" and not icon:
            icon = value
    if not name or not command:
        return None
    return DiscoveredApp(name, command, str(path), "desktop-file", icon)


def _linux_apps() -> List[DiscoveredApp]:
    apps: List[DiscoveredApp] = []
    roots = [Path("/usr/share/applications"), Path("/usr/local/share/applications"),
             Path.home() / ".local" / "share" / "applications"]
    seen_paths: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        try:
            entries = root.glob("*.desktop")
        except OSError:
            continue
        for entry in entries:
            if str(entry) in seen_paths:
                continue
            seen_paths.add(str(entry))
            app = _parse_desktop_file(entry)
            if app:
                apps.append(app)
    return _dedupe(apps)


def scan_installed_apps() -> List[DiscoveredApp]:
    """Return every discoverable application on the current OS."""

    system = platform.system()
    if system == "Windows":
        apps = _windows_apps()
    elif system == "Darwin":
        apps = _macos_apps()
    else:
        apps = _linux_apps()
    return apps


# ----------------------------------------------------------------------
# Cache (settings stay available even when a scan is slow or blocked)
# ----------------------------------------------------------------------
def save_cache(path: str | Path, apps: List[DiscoveredApp]) -> None:
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps([app.to_dict() for app in apps], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_cache(path: str | Path) -> List[DiscoveredApp]:
    source = Path(path).expanduser()
    if not source.is_file():
        return []
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        return [DiscoveredApp.from_dict(item) for item in data if isinstance(item, dict)]
    except (OSError, json.JSONDecodeError, TypeError):
        return []


# ----------------------------------------------------------------------
# Launching and focusing
# ----------------------------------------------------------------------
def launch_app(app: DiscoveredApp | str) -> Tuple[bool, str]:
    """Launch an app object, a name from the inventory, or a URL."""

    target = app if isinstance(app, str) else app.command
    if not target:
        return False, "No command supplied"
    if target.startswith(("http://", "https://", "www.")):
        webbrowser.open(target if not target.startswith("www.") else "https://" + target)
        return True, f"Opened {target}"

    system = platform.system()
    try:
        if system == "Windows" and target.lower().endswith(".lnk"):
            os.startfile(target)  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            parts = shlex.split(target)
            if not parts:
                return False, f"Empty command for {target}"
            subprocess.Popen(parts, start_new_session=True)
        return True, f"Launched {target}"
    except Exception as exc:
        # Resolve by name as a last resort (e.g. a registry icon path that is
        # not executable): try PATH directly.
        if isinstance(app, DiscoveredApp):
            try:
                subprocess.Popen([app.name], shell=system == "Windows")
                return True, f"Launched {app.name} from PATH"
            except Exception as second_exc:
                return False, f"Could not launch {app.name}: {exc} / {second_exc}"
        return False, f"Could not launch {target}: {exc}"


def running_process_names() -> List[str]:
    """Best-effort list of process names (used to focus already-open apps)."""

    system = platform.system()
    try:
        if system == "Windows":
            output = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"], text=True, timeout=4
            )
            return [line.split(',')[0].strip('"') for line in output.splitlines() if line]
        output = subprocess.check_output(["ps", "-eo", "comm"], text=True, timeout=4)
        return [Path(line.strip()).name for line in output.splitlines() if line.strip()]
    except Exception:
        return []


def _focus_windows(name: str) -> Tuple[bool, str]:
    try:
        import ctypes
        from ctypes import wintypes

        EnumProc = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
        )
        found: List[Tuple[Any, str]] = []

        def callback(hwnd: Any, _data: Any) -> bool:
            if not ctypes.windll.user32.IsWindowVisible(hwnd):
                return True
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
                found.append((hwnd, buffer.value))
            return True

        ctypes.windll.user32.EnumWindows(EnumProc(callback), 0)
        needle = name.casefold()
        for hwnd, title in found:
            if needle in title.casefold():
                ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                ctypes.windll.user32.SetForegroundWindow(hwnd)
                return True, f"Focused {title}"
        return False, f"No open window matching '{name}'"
    except Exception as exc:
        return False, f"Windows focus failed: {exc}"


def focus_app(name: str) -> Tuple[bool, str]:
    """Bring an already-running application window to the foreground."""

    if not name:
        return False, "No target supplied"
    system = platform.system()
    if system == "Windows":
        return _focus_windows(name)
    if system == "Darwin":
        try:
            script = f'tell application "{name}" to activate'
            subprocess.run(["osascript", "-e", script], check=True, timeout=5)
            return True, f"Focused {name}"
        except Exception as exc:
            return False, f"macOS focus failed: {exc}"
    for tool in ("wmctrl", "xdotool"):
        if not shutil_which(tool):
            continue
        try:
            if tool == "wmctrl":
                subprocess.run(["wmctrl", "-a", name], check=True, timeout=5)
            else:
                subprocess.run(
                    ["xdotool", "search", "--name", name, "windowactivate"], check=True, timeout=5
                )
            return True, f"Focused {name}"
        except Exception as exc:
            return False, f"{tool} focus failed: {exc}"
    return False, "Install wmctrl or xdotool to focus existing windows on Linux"


def shutil_which(tool: str) -> bool:
    """Thin wrapper kept separate so tests can monkeypatch PATH lookups."""

    import shutil

    return shutil.which(tool) is not None


def resolve_app(name: str, apps: List[DiscoveredApp]) -> Optional[DiscoveredApp]:
    """Resolve a spoken name against the inventory (exact, then prefix, then substring)."""

    needle = _clean_name(name).casefold()
    if not needle:
        return None
    for app in apps:
        if app.name.casefold() == needle:
            return app
    for app in apps:
        if app.name.casefold().startswith(needle):
            return app
    for app in apps:
        if needle in app.name.casefold():
            return app
    return None
