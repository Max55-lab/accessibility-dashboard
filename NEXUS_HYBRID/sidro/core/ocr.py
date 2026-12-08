"""Run Tesseract OCR reliably, regardless of where the binary lives.

The Tesseract binary is optional. It may already be on ``PATH`` (a system
install) or live in the application's own tools folder, which
:mod:`sidro.core.tools_setup` downloads on first run. This module is the only
place that knows how to find it, how to pick a language, and how to decode its
output.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional


def resolve_tesseract() -> Optional[str]:
    """Return a usable Tesseract executable path, or None."""
    # 1. Bundled copy (shipped inside the frozen .exe) wins: tested version.
    try:
        from sidro.core.tools_setup import bundled_tesseract_path

        bundled = bundled_tesseract_path()
        if bundled and Path(bundled).is_file():
            return str(bundled)
    except Exception:
        pass
    # 2. A manually installed copy in SIDRO's tools folder.
    try:
        from sidro.core.tools_setup import tesseract_path

        local = tesseract_path()
        if local and Path(local).is_file():
            return str(local)
    except Exception:
        pass
    # 3. Anything on PATH.
    found = shutil.which("tesseract")
    if found:
        return found
    # 4. Common Windows install locations (UB Mannheim puts it here).
    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if Path(candidate).is_file():
            return candidate
    return None


def installed_languages(tesseract: str) -> set[str]:
    """Languages Tesseract can actually read on this machine."""
    try:
        cp = subprocess.run(
            [tesseract, "--list-langs"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except Exception:
        return set()
    names = set()
    for line in (cp.stdout or "").splitlines() + (cp.stderr or "").splitlines():
        line = line.strip()
        if line and not line.lower().startswith("list of") and line.lower() != "osd":
            names.add(line)
    return names


def pick_language(bcs: bool, available: Optional[set[str]] = None) -> str:
    """Choose a ``-l`` argument that exists on this machine."""
    if available is None:
        available = set()
    wanted = ["eng"]
    if bcs:
        wanted = ["bos", "hrv", "srp_latn", "eng"]
    chosen = [lang for lang in wanted if (not available or lang in available)]
    if not chosen:
        chosen = ["eng"] if "eng" in available or not available else sorted(available)[:1]
    return "+".join(chosen)


def ocr_text(
    image_path: str,
    tesseract: Optional[str] = None,
    language: str = "eng",
    timeout_s: int = 60,
    psm: int = 6,
) -> tuple[int, str]:
    """Run Tesseract on an image file and return ``(returncode, text)``."""
    if tesseract is None:
        tesseract = resolve_tesseract()
    if not tesseract:
        return 1, "Tesseract is not installed."
    cmd = [tesseract, image_path, "stdout", "--psm", str(psm), "-l", language]
    try:
        cp = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except Exception as exc:
        return 1, str(exc)
    out = (cp.stdout or "").strip()
    if cp.returncode != 0 or not out:
        err = (cp.stderr or "").strip()
        return cp.returncode or 1, err or "nothing was recognised"
    return 0, out


def tesseract_available() -> bool:
    return resolve_tesseract() is not None
