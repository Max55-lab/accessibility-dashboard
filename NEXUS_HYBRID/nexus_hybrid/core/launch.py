from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Tuple


@dataclass(frozen=True)
class SystemAction:
    key: str
    label: str
    hint: str
    run: Callable[[], Tuple[bool, str]]


def _open_with_system(target: str) -> None:
    system = sys.platform
    if system.startswith("win"):
        os.startfile(target)  # type: ignore[attr-defined]
    elif system == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def _browser() -> Tuple[bool, str]:
    webbrowser.open("https://www.google.com")
    return True, "Opened the web browser."


def _files() -> Tuple[bool, str]:
    home = str(Path.home())
    _open_with_system(home)
    return True, f"Opened {home}"


def _editor() -> Tuple[bool, str]:
    if sys.platform.startswith("win"):
        subprocess.Popen(["notepad"])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-a", "TextEdit"])
    else:
        for exe in ("gedit", "kate", "xed", "mousepad"):
            try:
                subprocess.Popen([exe])
                break
            except Exception:
                continue
        else:
            raise RuntimeError("No text editor found.")
    return True, "Opened a text editor."


def _calculator() -> Tuple[bool, str]:
    if sys.platform.startswith("win"):
        subprocess.Popen(["calc"])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-a", "Calculator"])
    else:
        for exe in ("gnome-calculator", "kcalc", "galculator"):
            try:
                subprocess.Popen([exe])
                break
            except Exception:
                continue
        else:
            raise RuntimeError("No calculator found.")
    return True, "Opened the calculator."


def _safe(fn: Callable[[], Tuple[bool, str]]) -> Tuple[bool, str]:
    try:
        return fn()
    except Exception as exc:
        return False, str(exc)


SYSTEM_ACTIONS = [
    SystemAction("browser", "Open web browser", "Goes to the internet", lambda: _safe(_browser)),
    SystemAction("files", "Open my files", "Opens your home folder", lambda: _safe(_files)),
    SystemAction("editor", "Open text editor", "Write something", lambda: _safe(_editor)),
    SystemAction("calculator", "Open calculator", "Do some maths", lambda: _safe(_calculator)),
]
