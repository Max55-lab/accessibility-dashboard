# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe: one file, no console window.

    python -m pip install pyinstaller
    python -m PyInstaller NEXUS_HYBRID.spec

Build on the OS you want to ship - PyInstaller does not cross-compile.
The result is a single ``dist/NEXUS_HYBRID`` (``.exe`` on Windows).
"""

import os
import sys

_hidden = [
    "pynput",
    "pynput.keyboard",
    "pynput.mouse",
    "pyttsx3",
    "pyttsx3.drivers",
    "PyQt6.QtMultimedia",
]
if sys.platform == "win32":
    _hidden += ["pyttsx3.drivers.sapi5", "pywinauto", "pywin32"]
elif sys.platform == "darwin":
    _hidden += ["pyttsx3.drivers.nsss"]
else:
    _hidden += ["pyttsx3.drivers.espeak"]

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=os.environ.get("NEXUS_BINARY_NAME", "NEXUS_HYBRID"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)