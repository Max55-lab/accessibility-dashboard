"""Self-test: what this computer has, and what still needs setting up.

Used by ``python app.py --self-test`` and by the Tutorial & help page. Every
check is read-only: nothing is installed, started or sent anywhere.
"""

from __future__ import annotations

import os
import platform
import sys
from dataclasses import dataclass
from typing import List

from sidro.core.profiles import settings_path
from sidro.core.voice import available_backends


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def _adapter_checks(adapter) -> List[Check]:
    if adapter is None:
        return [Check("Platform adapter", False, "no accessibility adapter for this system")]
    try:
        ok, message = adapter.availability()
    except Exception as exc:
        ok, message = False, str(exc)
    return [
        Check("Platform adapter", True, adapter.platform_name),
        Check("Other apps' controls", ok, message),
    ]


def _platform_checks(adapter) -> List[Check]:
    """Permission checks a platform adds beyond the generic adapter check."""
    if adapter is None:
        return []
    try:
        entries = adapter.extra_checks() or []
    except Exception:
        return []
    checks: List[Check] = []
    for entry in entries:
        try:
            name, ok, detail = entry[0], entry[1], entry[2]
        except Exception:
            continue
        checks.append(Check(str(name), bool(ok), str(detail)))
    return checks


def _speech_check(speech) -> Check:
    if speech is None:
        try:
            from sidro.core.speech import SpeechOutput

            speech = SpeechOutput()
        except Exception as exc:
            return Check("Spoken voice", False, str(exc))
    if getattr(speech, "available", False):
        return Check("Spoken voice", True, "system text-to-speech is ready")
    return Check("Spoken voice", False, getattr(speech, "error", "") or "no text-to-speech engine")


def run_checks(adapter=None, speech=None) -> List[Check]:
    """All checks, in the order they are shown. Never raises."""
    checks = [Check("Python", sys.version_info >= (3, 10), platform.python_version())]
    try:
        from PyQt6.QtCore import QT_VERSION_STR

        checks.append(Check("Qt (PyQt6)", True, f"Qt {QT_VERSION_STR}"))
    except Exception as exc:
        checks.append(Check("Qt (PyQt6)", False, f"not available: {exc}"))

    path = settings_path()
    folder = path.parent if path.parent.exists() else path.parent.parent
    checks.append(Check("Settings file", os.access(folder, os.W_OK), str(path)))

    if adapter is None:
        try:
            from sidro.platforms.factory import create_adapter

            adapter = create_adapter()
        except Exception:
            adapter = None
    checks.extend(_adapter_checks(adapter))
    checks.extend(_platform_checks(adapter))
    checks.append(_speech_check(speech))

    try:
        import pynput  # noqa: F401

        checks.append(Check("Pointer and key sending", True, "pynput is installed"))
    except Exception as exc:
        checks.append(Check("Pointer and key sending", False, f"install pynput: {exc}"))

    try:
        from sidro.ui.audio_recorder import AudioRecorder

        found = AudioRecorder().available
        checks.append(
            Check(
                "Microphone",
                True,
                "a default microphone was found" if found else "none found (optional: only voice commands need one)",
            )
        )
    except Exception as exc:
        checks.append(Check("Microphone", True, f"could not check ({exc}) (optional)"))

    backends = available_backends()
    checks.append(
        Check(
            "Voice commands",
            True,
            "speech engine: " + ", ".join(backends)
            if backends
            else "no speech engine - the on-screen command keypad works without one (F10)",
        )
    )

    try:
        import cv2  # noqa: F401

        # The tracker needs the Haar face detector, not just the cv2 import.
        if not hasattr(cv2, "CascadeClassifier"):
            raise RuntimeError("this OpenCV build has no CascadeClassifier")
        cascade_file = os.path.join(
            getattr(cv2.data, "haarcascades", ""),
            "haarcascade_frontalface_default.xml",
        )
        if not os.path.exists(cascade_file):
            raise RuntimeError("Haar cascade data file is missing")
        checks.append(
            Check("Built-in camera head tracking", True, f"OpenCV {cv2.__version__} ready")
        )
    except Exception as exc:
        checks.append(
            Check(
                "Built-in camera head tracking",
                False,
                f"OpenCV not available (optional): {exc}",
            )
        )
    return checks


def all_ok(checks: List[Check]) -> bool:
    return all(check.ok for check in checks)


def format_report(checks: List[Check]) -> str:
    lines = ["SIDRO self-test", ""]
    lines.extend(f"[{'OK' if check.ok else '--'}] {check.name}: {check.detail}" for check in checks)
    passed = sum(1 for check in checks if check.ok)
    lines.extend(["", f"{passed} of {len(checks)} checks passed."])
    return "\n".join(lines)
