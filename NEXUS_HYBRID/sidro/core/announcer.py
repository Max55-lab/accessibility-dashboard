"""Speak the interface to blind users, through their screen reader when possible.

Two paths, in this order:

1. NVDA on Windows, through the small ``nvdaControllerClient`` DLL that NVDA
   ships. This is the same route NVDA add-ons and games use; speech goes
   through the user's own voice, rate and punctuation settings.
2. The local SAPI/``pyttsx3`` voice, but only when no screen reader is running
   (otherwise the person would hear everything twice).

JAWS, Narrator, Orca and VoiceOver are detected so SIDRO does not talk over
them; Qt's accessible alerts still reach those readers.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from typing import Optional

from sidro.core.speech import SpeechOutput

_SCREEN_READER_CACHE: Optional[str] = None
_NVDA_LIB = None
_NVDA_TRIED = False


def _no_window_flag() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0


def _running_processes() -> str:
    """A lower-case list of running process names, or '' when it cannot be read."""
    try:
        if sys.platform == "win32":
            proc = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=_no_window_flag(),
            )
            return (proc.stdout or "").lower()
        if sys.platform == "darwin":
            proc = subprocess.run(
                ["pgrep", "-fl", "VoiceOver"], capture_output=True, text=True, timeout=2
            )
            return (proc.stdout or "").lower()
        proc = subprocess.run(
            ["pgrep", "-fl", "orca"], capture_output=True, text=True, timeout=2
        )
        return (proc.stdout or "").lower()
    except Exception:
        return ""


def _load_nvda():
    """Load NVDA's controller client, if NVDA is installed. Never raises."""
    global _NVDA_LIB, _NVDA_TRIED
    if _NVDA_TRIED:
        return _NVDA_LIB
    _NVDA_TRIED = True
    if sys.platform != "win32":
        return None
    names = ("nvdaControllerClient64.dll", "nvdaControllerClient.dll")
    folders = [
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
    ]
    candidates = list(names)
    for folder in folders:
        if folder:
            for name in names:
                candidates.append(os.path.join(folder, "NVDA", name))
    for candidate in candidates:
        try:
            lib = ctypes.WinDLL(candidate)  # type: ignore[attr-defined]
            lib.nvdaController_testIfRunning.restype = ctypes.c_int
            lib.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
            lib.nvdaController_speakText.restype = ctypes.c_int
            lib.nvdaController_cancelSpeech.restype = ctypes.c_int
            if lib.nvdaController_testIfRunning() == 0:
                _NVDA_LIB = lib
                break
        except Exception:
            continue
    return _NVDA_LIB


def screen_reader_name() -> str:
    """The screen reader currently running, or '' when none was found."""
    global _SCREEN_READER_CACHE
    if _SCREEN_READER_CACHE is not None:
        return _SCREEN_READER_CACHE
    if _load_nvda() is not None:
        _SCREEN_READER_CACHE = "NVDA"
        return _SCREEN_READER_CACHE
    processes = _running_processes()
    if "jfw.exe" in processes or "jaws.exe" in processes:
        _SCREEN_READER_CACHE = "JAWS"
    elif "narrator.exe" in processes:
        _SCREEN_READER_CACHE = "Narrator"
    elif "voiceover" in processes:
        _SCREEN_READER_CACHE = "VoiceOver"
    elif "orca" in processes:
        _SCREEN_READER_CACHE = "Orca"
    else:
        _SCREEN_READER_CACHE = ""
    return _SCREEN_READER_CACHE


def reset_screen_reader_cache() -> None:
    """Used by the self-test after the user starts or stops a screen reader."""
    global _SCREEN_READER_CACHE
    _SCREEN_READER_CACHE = None


class Announcer:
    """One place that decides whether interface text should be spoken."""

    def __init__(self, speech: SpeechOutput, enabled: bool = True) -> None:
        self.speech = speech
        self.enabled = bool(enabled)
        self.screen_reader = screen_reader_name()

    @property
    def using_screen_reader(self) -> bool:
        return bool(self.screen_reader)

    @property
    def will_speak(self) -> bool:
        """True when the local voice should be used for interface text."""
        return self.enabled and not self.using_screen_reader

    def announce(self, text: str) -> str:
        """Speak interface text; return which route was used."""
        text = " ".join(str(text or "").split())
        if not text:
            return "none"
        nvda = _load_nvda()
        if nvda is not None:
            try:
                nvda.nvdaController_speakText(text[:4000])
                return "NVDA"
            except Exception:
                pass
        if self.will_speak:
            try:
                self.speech.speak(text)
                return "voice"
            except Exception:
                return "error"
        return "screen-reader"

    def cancel(self) -> None:
        nvda = _load_nvda()
        if nvda is not None:
            try:
                nvda.nvdaController_cancelSpeech()
            except Exception:
                pass
        try:
            self.speech.stop()
        except Exception:
            pass
