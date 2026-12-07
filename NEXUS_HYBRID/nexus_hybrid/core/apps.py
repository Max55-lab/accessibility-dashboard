"""Discover and launch applications installed on this computer.

Pure parsing helpers are kept separate from OS calls so they can be tested.
"""

from __future__ import annotations

import os
import platform
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


@dataclass(frozen=True)
class InstalledApp:
    name: str
    target: str
    source: str  # "windows-start-menu" | "macos-applications" | "linux-desktop"


def parse_desktop_entry(text: str) -> Optional[Dict[str, str]]:
    """Return a Linux .desktop entry's fields, or None if it should be hidden."""
    fields: Dict[str, str] = {}
    in_entry = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields[key.strip()] = value.strip()
    if not fields:
        return None
    if fields.get("Type", "Application") != "Application":
        return None
    if fields.get("NoDisplay", "").lower() == "true":
        return None
    if fields.get("Hidden", "").lower() == "true":
        return None
    if not fields.get("Name") or not fields.get("Exec"):
        return None
    return fields


def desktop_exec_argv(exec_line: str) -> List[str]:
    """Strip .desktop field codes and split an Exec line into an argv list."""
    cleaned = (
        exec_line.replace("%U", "")
        .replace("%F", "")
        .replace("%u", "")
        .replace("%f", "")
        .replace("%i", "")
        .replace("%c", "")
        .replace("%k", "")
        .replace("%%", "%")
    )
    return shlex.split(cleaned)


def windows_start_menu_dirs(env: Optional[Dict[str, str]] = None) -> List[Path]:
    env = env if env is not None else dict(os.environ)
    dirs: List[Path] = []
    for root in (env.get("APPDATA"), env.get("PROGRAMDATA")):
        if root:
            dirs.append(Path(root) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return [d for d in dirs if d.is_dir()]


def macos_app_dirs(home: Optional[Path] = None) -> List[Path]:
    home = home or Path.home()
    return [d for d in (Path("/Applications"), Path("/System/Applications"), home / "Applications") if d.is_dir()]


def linux_desktop_dirs(
    env: Optional[Dict[str, str]] = None, home: Optional[Path] = None
) -> List[Path]:
    env = env if env is not None else dict(os.environ)
    home = home or Path.home()
    data_home = Path(env.get("XDG_DATA_HOME", str(home / ".local" / "share")))
    dirs = [
        Path("/usr/share/applications"),
        Path("/usr/local/share/applications"),
        data_home / "applications",
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    return [d for d in dirs if d.is_dir()]


def _dedupe(apps: List[InstalledApp]) -> List[InstalledApp]:
    seen = set()
    out: List[InstalledApp] = []
    for app in apps:
        key = app.name.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(app)
    return out


def discover_apps(
    system: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    home: Optional[Path] = None,
    limit: int = 400,
) -> List[InstalledApp]:
    """List installed apps visible to the current user (no launching)."""
    system = system or platform.system()
    env = env if env is not None else dict(os.environ)
    home = home or Path.home()
    apps: List[InstalledApp] = []

    if system == "Windows":
        for base in windows_start_menu_dirs(env):
            for path in base.rglob("*.lnk"):
                apps.append(InstalledApp(path.stem, str(path), "windows-start-menu"))
                if len(apps) >= limit:
                    break
    elif system == "Darwin":
        for base in macos_app_dirs(home):
            for path in base.glob("*.app"):
                apps.append(InstalledApp(path.stem, str(path), "macos-applications"))
                if len(apps) >= limit:
                    break
    else:
        for base in linux_desktop_dirs(env, home):
            for path in base.glob("*.desktop"):
                try:
                    entry = parse_desktop_entry(path.read_text(encoding="utf-8", errors="replace"))
                except Exception:
                    continue
                if entry is None:
                    continue
                apps.append(InstalledApp(entry["Name"], str(path), "linux-desktop"))
                if len(apps) >= limit:
                    break

    return sorted(_dedupe(apps), key=lambda a: a.name.lower())


def find_app(apps: List[InstalledApp], query: str) -> Optional[InstalledApp]:
    """Fuzzy lookup used by voice commands ("open firefox")."""
    q = query.strip().lower()
    if not q:
        return None
    for app in apps:
        if app.name.lower() == q:
            return app
    for app in apps:
        if app.name.lower().startswith(q):
            return app
    for app in apps:
        if q in app.name.lower():
            return app
    return None


def launch_app(app: InstalledApp) -> tuple[bool, str]:
    try:
        if app.source == "linux-desktop":
            entry = parse_desktop_entry(Path(app.target).read_text(encoding="utf-8", errors="replace"))
            if entry is None:
                return False, f"Could not read {app.target}"
            argv = desktop_exec_argv(entry["Exec"])
            if not argv:
                return False, "That app has no run command."
            subprocess.Popen(argv)
        elif app.source == "macos-applications":
            subprocess.Popen(["open", app.target])
        else:
            os.startfile(app.target)  # type: ignore[attr-defined]
    except Exception as exc:
        return False, f"Could not open {app.name}: {exc}"
    return True, f"Opened {app.name}"
