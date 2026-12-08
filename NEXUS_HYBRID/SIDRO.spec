# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe: one file, no console window.

    python -m pip install pyinstaller
    python -m PyInstaller SIDRO.spec

Build on the OS you want to ship - PyInstaller does not cross-compile.
The result is a single ``dist/SIDRO`` (``.exe`` on Windows).
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

_hidden = [
    "pynput",
    "pynput.keyboard",
    "pynput.mouse",
    "pyttsx3",
    "pyttsx3.drivers",
    "PyQt6.QtMultimedia",
    "cv2",
    "numpy",
]
if sys.platform == "win32":
    _hidden += ["pyttsx3.drivers.sapi5", "pywinauto", "pywin32"]
elif sys.platform == "darwin":
    _hidden += ["pyttsx3.drivers.nsss"]
else:
    _hidden += ["pyttsx3.drivers.espeak"]

# OpenCV is imported lazily by the camera tracker, so PyInstaller would not
# otherwise bundle it (or its Haar-cascade data files). collect_all pulls in
# the submodules, binaries and the cascade XMLs.
_cv2_datas, _cv2_binaries, _cv2_hidden = collect_all("cv2")
_np_datas, _np_binaries, _np_hidden = collect_all("numpy")

# Icons and the checkbox/chevron glyphs live next to the code and are loaded by
# path, so a frozen build has to ship them explicitly.
_root = os.path.abspath(SPECPATH)
_ui_assets = [
    (os.path.join(_root, "sidro", "ui", "assets"), "sidro/ui/assets"),
]

# Bundle Tesseract OCR when it is installed on the build machine, so end users
# do not have to download or install anything.
_tesseract_src = None
for _candidate in (
    os.environ.get("TESSERACT_HOME", ""),
    r"C:\Program Files\Tesseract-OCR",
    r"C:\Program Files (x86)\Tesseract-OCR",
):
    if _candidate and os.path.isfile(os.path.join(_candidate, "tesseract.exe")):
        _tesseract_src = _candidate
        break
if _tesseract_src:
    _ui_assets.append((_tesseract_src, "tesseract"))

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=_cv2_binaries + _np_binaries,
    datas=_cv2_datas + _np_datas + _ui_assets,
    hiddenimports=_hidden + _cv2_hidden + _np_hidden,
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
    name=os.environ.get("SIDRO_BINARY_NAME", "SIDRO"),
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