"""Locate the optional Tesseract binary Sidro uses for OCR.

Tesseract is expected to be either bundled with the application (build time)
or already installed on the machine. Nothing is downloaded or installed at
runtime.
"""

from __future__ import annotations

import os
import platform
import sys
from pathlib import Path
from typing import Optional


def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def bundled_tesseract_dir() -> Optional[Path]:
    """Directory where Tesseract is bundled inside a frozen build."""
    candidates: list[Path] = []
    if _is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "tesseract")
        candidates.append(Path(sys.executable).resolve().parent / "tesseract")
    else:
        here = Path(__file__).resolve().parent.parent.parent
        candidates.append(here / "tools" / "tesseract")
        candidates.append(here / "tesseract")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def bundled_tesseract_path() -> Optional[Path]:
    directory = bundled_tesseract_dir()
    if directory is None:
        return None
    for relative in (Path("bin") / "tesseract.exe", Path("tesseract.exe"),
                     Path("bin") / "tesseract", Path("tesseract")):
        candidate = directory / relative
        if candidate.is_file():
            return candidate
    return None


def tools_root() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif platform.system() == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "SIDRO" / "tools"


def tesseract_dir() -> Path:
    return tools_root() / "tesseract"


def tesseract_path() -> Optional[Path]:
    """A manually downloaded copy, if one exists."""
    if os.name == "nt":
        for relative in (Path("bin") / "tesseract.exe", Path("tesseract.exe")):
            candidate = tesseract_dir() / relative
            if candidate.is_file():
                return candidate
    else:
        for relative in (Path("bin") / "tesseract", Path("tesseract")):
            candidate = tesseract_dir() / relative
            if candidate.is_file():
                return candidate
    return None
