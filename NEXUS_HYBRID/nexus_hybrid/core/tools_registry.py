"""Catalogue of optional external tools this app can use.

Only tools that genuinely help the app are listed here. Many of the repositories
in the project's reference list (EEG hardware, game engines, browsers, camera
demos) are not integrations for an accessibility shell and are intentionally
not part of the app.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional


@dataclass(frozen=True)
class ToolEntry:
    key: str
    name: str
    repo: str
    purpose: str
    helps: str
    category: str
    platforms: str
    commands: tuple = ()
    modules: tuple = ()
    paths: tuple = ()


@dataclass(frozen=True)
class ToolStatus:
    entry: ToolEntry
    found_path: str

    @property
    def available(self) -> bool:
        return bool(self.found_path)


CATALOG: List[ToolEntry] = [
    ToolEntry(
        key="tesseract",
        name="Tesseract OCR",
        repo="https://github.com/tesseract-ocr/tesseract",
        purpose="Read text out of pictures and screenshots.",
        helps="Turn a photo of a letter, form or screen into text this app can speak.",
        category="Documents & OCR",
        platforms="Windows / macOS / Linux",
        commands=("tesseract",),
    ),
    ToolEntry(
        key="ghostscript",
        name="Ghostscript",
        repo="https://github.com/ArtifexSoftware/ghostpdl",
        purpose="PDF and PostScript processing underneath OCRmyPDF.",
        helps="Needed by OCRmyPDF to make scanned PDFs searchable and readable.",
        category="Documents & OCR",
        platforms="Windows / macOS / Linux",
        commands=("gswin64c", "gswin32c", "gs"),
    ),
    ToolEntry(
        key="ocrmypdf",
        name="OCRmyPDF",
        repo="https://github.com/ocrmypdf/OCRmyPDF",
        purpose="Adds a real text layer to scanned PDFs.",
        helps="Makes scanned documents readable aloud and searchable.",
        category="Documents & OCR",
        platforms="Windows / macOS / Linux",
        commands=("ocrmypdf",),
    ),
    ToolEntry(
        key="whispercpp",
        name="whisper.cpp",
        repo="https://github.com/ggml-org/whisper.cpp",
        purpose="Offline speech recognition.",
        helps="Voice commands without sending audio anywhere, even on a slow laptop.",
        category="Voice",
        platforms="Windows / macOS / Linux",
        commands=("whisper-cli", "whisper-cpp"),
    ),
    ToolEntry(
        key="whisper",
        name="OpenAI Whisper",
        repo="https://github.com/openai/whisper",
        purpose="Offline speech recognition in Python.",
        helps="Understands unclear or accented speech better than small models.",
        category="Voice",
        platforms="Windows / macOS / Linux",
        commands=("whisper",),
        modules=("whisper",),
    ),
    ToolEntry(
        key="coqui_tts",
        name="Coqui TTS",
        repo="https://github.com/coqui-ai/TTS",
        purpose="Higher quality offline text-to-speech voices.",
        helps="A clearer speaking voice than the default system voice.",
        category="Voice",
        platforms="Windows / macOS / Linux",
        modules=("TTS",),
    ),
    ToolEntry(
        key="nvda",
        name="NVDA screen reader",
        repo="https://github.com/nvaccess/nvda",
        purpose="Full, free screen reader for Windows.",
        helps="NEXUS adds helpers; NVDA does complete screen reading and Braille.",
        category="Screen readers",
        platforms="Windows",
        paths=(r"C:\Program Files (x86)\NVDA\nvda.exe", r"C:\Program Files\NVDA\nvda.exe"),
    ),
    ToolEntry(
        key="lighthouse",
        name="Lighthouse",
        repo="https://github.com/GoogleChrome/lighthouse",
        purpose="Checks how accessible a web page is.",
        helps="Find pages and forms that will be hard for you before you rely on them.",
        category="Web accessibility",
        platforms="Windows / macOS / Linux",
        commands=("lighthouse",),
    ),
    ToolEntry(
        key="axe",
        name="axe-core",
        repo="https://github.com/dequelabs/axe-core",
        purpose="Accessibility rules engine used by browser audits.",
        helps="Reports concrete accessibility problems in web pages.",
        category="Web accessibility",
        platforms="Windows / macOS / Linux",
        modules=("axe_selenium_python",),
        commands=("axe",),
    ),
    ToolEntry(
        key="opencv",
        name="OpenCV",
        repo="https://github.com/opencv/opencv",
        purpose="Camera and image processing.",
        helps="Back end for camera-based head or eye pointing modules.",
        category="Devices & input",
        platforms="Windows / macOS / Linux",
        modules=("cv2",),
    ),
    ToolEntry(
        key="powertoys",
        name="Microsoft PowerToys",
        repo="https://github.com/microsoft/PowerToys",
        purpose="System-wide Windows utilities.",
        helps="Extra shortcuts, window layouts and mouse helpers that work with NEXUS.",
        category="Keyboard & input",
        platforms="Windows",
        paths=(r"C:\Program Files\PowerToys\PowerToys.exe",),
    ),
    ToolEntry(
        key="karabiner",
        name="Karabiner-Elements",
        repo="https://github.com/pqrs-org/Karabiner-Elements",
        purpose="Deep keyboard remapping on macOS.",
        helps="Turn awkward key combinations into single keys for sticky-key users.",
        category="Keyboard & input",
        platforms="macOS",
        paths=("/Applications/Karabiner-Elements.app",),
    ),
    ToolEntry(
        key="keyd",
        name="keyd",
        repo="https://github.com/rvaiya/keyd",
        purpose="Keyboard remapping on Linux.",
        helps="Make modifier combinations one-handed or one-key.",
        category="Keyboard & input",
        platforms="Linux",
        commands=("keyd",),
    ),
    ToolEntry(
        key="autohotkey",
        name="AutoHotkey",
        repo="https://github.com/AutoHotkey/AutoHotkey",
        purpose="Windows scripting and hotkeys.",
        helps="Automate repeated typing or key sequences without programming.",
        category="Keyboard & input",
        platforms="Windows",
        commands=("autohotkey",),
        paths=(r"C:\Program Files\AutoHotkey\AutoHotkey.exe",),
    ),
    ToolEntry(
        key="solaar",
        name="Solaar",
        repo="https://github.com/pwr-Solaar/Solaar",
        purpose="Control Logitech mice and keyboards on Linux.",
        helps="Adjust pointer speed and button mapping at the device level.",
        category="Devices & input",
        platforms="Linux",
        commands=("solaar",),
    ),
    ToolEntry(
        key="focuswriter",
        name="FocusWriter",
        repo="https://github.com/gottcode/focuswriter",
        purpose="Distraction-free writing.",
        helps="A calm writing space for cognitive and attention difficulties.",
        category="Reading & writing",
        platforms="Windows / macOS / Linux",
        commands=("focuswriter",),
    ),
    ToolEntry(
        key="opendyslexic",
        name="OpenDyslexic font",
        repo="https://github.com/antijingoist/opendyslexic",
        purpose="A typeface designed for dyslexic readers.",
        helps="Used by the dyslexia-friendly display option when installed.",
        category="Reading & writing",
        platforms="Windows / macOS / Linux",
        paths=(
            r"C:\Windows\Fonts\OpenDyslexic-Regular.otf",
            "/Library/Fonts/OpenDyslexic-Regular.otf",
            str(Path.home() / ".local/share/fonts/OpenDyslexic-Regular.otf"),
        ),
    ),
    ToolEntry(
        key="stylus",
        name="Stylus",
        repo="https://github.com/openstyles/stylus",
        purpose="Per-site browser restyling.",
        helps="Make individual websites readable: bigger text, high contrast, no animation.",
        category="Web accessibility",
        platforms="Browser extension",
    ),
]


def _find_module(name: str) -> Optional[str]:
    try:
        spec = importlib.util.find_spec(name)
    except Exception:
        return None
    if spec is None:
        return None
    return spec.origin or spec.name


def _find_path(candidate: str) -> Optional[str]:
    expanded = os.path.expandvars(os.path.expanduser(candidate))
    return expanded if Path(expanded).exists() else None


def check(entry: ToolEntry) -> ToolStatus:
    for command in entry.commands:
        found = shutil.which(command)
        if found:
            return ToolStatus(entry, found)
    for module in entry.modules:
        found = _find_module(module)
        if found:
            return ToolStatus(entry, found)
    for path in entry.paths:
        found = _find_path(path)
        if found:
            return ToolStatus(entry, found)
    return ToolStatus(entry, "")


SYSTEM_LABELS = {"Windows": "Windows", "Darwin": "macOS", "Linux": "Linux"}


def supports(entry: ToolEntry, system: Optional[str]) -> bool:
    """Whether a tool is relevant for the OS the user chose (or the real one)."""
    if not system:
        return True
    label = SYSTEM_LABELS.get(system, system)
    return label in entry.platforms or "Browser extension" in entry.platforms


def scan(system: Optional[str] = None) -> List[ToolStatus]:
    """Status of every catalog entry, optionally only those for one system."""
    return [check(entry) for entry in CATALOG if supports(entry, system)]


def by_category(statuses: List[ToolStatus], category: str) -> List[ToolStatus]:
    return [s for s in statuses if s.entry.category == category]


def categories(statuses: List[ToolStatus]) -> List[str]:
    seen: List[str] = []
    for status in statuses:
        if status.entry.category not in seen:
            seen.append(status.entry.category)
    return seen


def missing_essential() -> List[ToolStatus]:
    """Tools that unlock the voice features when present."""
    essential = {"whispercpp", "whisper"}
    return [s for s in scan() if s.entry.key in essential and not s.available]
