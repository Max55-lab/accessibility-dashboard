"""Locate the Tesseract binary bundled with Sidro.

Tesseract is shipped inside the frozen build at build time. A system install
on ``PATH`` is also accepted as a fallback. Nothing is downloaded or
installed at runtime.
"""

from __future__ import annotations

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
