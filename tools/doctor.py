"""NEXUS ACCESS environment diagnostics; never opens camera or microphone."""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = ("PyQt6", "pynput")
OPTIONAL = (
    ("numpy", "Eye tracking / image processing"),
    ("cv2", "Eye tracking / OCR image handling"),
    ("mediapipe", "Webcam gaze tracking"),
    ("vosk", "Offline voice commands"),
    ("sounddevice", "Microphone capture"),
    ("pyttsx3", "Offline text-to-speech"),
    ("comtypes", "Native Windows UI Automation"),
    ("pytesseract", "Tesseract OCR Python bridge"),
    ("pytest", "Automated tests"),
)

PYTHON_MIN = (3, 10)
PYTHON_MAX_EXCLUSIVE = (3, 15)


def python_supported(version_info=None) -> bool:
    """Return True for the Python versions this project is tested against.

    The lower bound is the declared ``requires-python`` floor; the upper bound
    is deliberately conservative but still allows current 3.13/3.14 releases.
    """

    info = version_info if version_info is not None else sys.version_info
    return PYTHON_MIN <= tuple(info[:2]) < PYTHON_MAX_EXCLUSIVE


def module_exists(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False

def main() -> int:
    print("NEXUS ACCESS — Environment Doctor")
    print("=" * 42)
    print(f"OS: {platform.platform()}")
    print(f"Python: {sys.version.split()[0]} ({struct.calcsize('P') * 8}-bit)")
    supported_python = python_supported()
    print(f"Supported Python: {'YES' if supported_python else 'NO - use Python 3.10 or newer (3.13 tested)'}")
    print(f"Project: {ROOT}")
    print(f"Working directory writable: {'YES' if os.access(ROOT, os.W_OK) else 'NO'}")
    print()

    missing_required = []
    print("Core dependencies:")
    for name in REQUIRED:
        ready = module_exists(name)
        print(f"  [{'OK' if ready else 'MISSING'}] {name}")
        if not ready:
            missing_required.append(name)

    print("\nOptional capabilities:")
    for name, purpose in OPTIONAL:
        print(f"  [{'OK' if module_exists(name) else 'OPTIONAL / MISSING'}] {name}: {purpose}")

    print("\nExternal tools:")
    for command, purpose in (
        ("tesseract", "Local OCR"),
        ("ocrmypdf", "Searchable PDF generation"),
        ("whisper-cli", "Optional Whisper.cpp transcription"),
        ("ffmpeg", "Media conversion / diagnostics"),
    ):
        print(f"  [{'OK' if shutil.which(command) else 'OPTIONAL / MISSING'}] {command}: {purpose}")

    print("\nLocal models:")
    for relative, purpose in (
        ("assets/models/vosk-model-small-en-us-0.15", "Bundled English Vosk model"),
        ("assets/models/face_landmarker.task", "MediaPipe Tasks face landmark model"),
    ):
        path = ROOT / relative
        print(f"  [{'OK' if path.exists() else 'OPTIONAL / MISSING'}] {relative}: {purpose}")

    print("\nPrivacy-safe checks:")
    print("  [OK] No camera was opened.")
    print("  [OK] No microphone was opened.")
    print("  [OK] No screen capture was performed.")

    if not os.access(ROOT, os.W_OK):
        print("\nWARNING: Project folder is not writable. Move it to a user-owned folder;")
        print("         the current version stores config, cache and logs beside the source.")
    if not supported_python:
        print("\nRESULT: Unsupported Python version. Use 64-bit Python 3.10 or newer (3.13 recommended).")
        return 1
    if missing_required:
        print("\nRESULT: Cannot start the desktop GUI until core dependencies are installed.")
        print("Install with: python -m pip install -e \".[dev,native]\"")
        return 1
    if platform.system() == "Windows" and struct.calcsize("P") * 8 != 64:
        print("\nWARNING: 64-bit Python is strongly recommended on Windows.")
    print("\nRESULT: Core Python dependencies are present. Optional features may still need setup.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
