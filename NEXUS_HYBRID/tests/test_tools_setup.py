from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest import mock

from sidro.core import tools_setup


def test_tools_root_uses_appdata_on_windows(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setenv("APPDATA", "C:/fake/appdata")
    assert tools_setup.tools_root() == Path("C:/fake/appdata") / "SIDRO" / "tools"


def test_tesseract_path_returns_none_when_absent(tmp_path, monkeypatch):
    monkeypatch.setattr(tools_setup, "tesseract_dir", lambda: tmp_path / "tesseract")
    assert tools_setup.tesseract_path() is None


def test_tesseract_path_finds_exe_in_bin(tmp_path, monkeypatch):
    directory = tmp_path / "tesseract"
    (directory / "bin").mkdir(parents=True)
    (directory / "bin" / "tesseract.exe").write_text("x")
    monkeypatch.setattr(tools_setup, "tesseract_dir", lambda: directory)
    assert tools_setup.tesseract_path() == directory / "bin" / "tesseract.exe"


def test_tesseract_path_finds_exe_at_root(tmp_path, monkeypatch):
    directory = tmp_path / "tesseract"
    directory.mkdir(parents=True)
    (directory / "tesseract.exe").write_text("x")
    monkeypatch.setattr(tools_setup, "tesseract_dir", lambda: directory)
    assert tools_setup.tesseract_path() == directory / "tesseract.exe"


def test_bundled_tesseract_path_none_when_not_frozen_and_absent(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    if hasattr(sys, "_MEIPASS"):
        monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    with mock.patch("sidro.core.tools_setup.Path.is_dir", return_value=False):
        assert tools_setup.bundled_tesseract_dir() is None
        assert tools_setup.bundled_tesseract_path() is None


def test_bundled_tesseract_path_finds_exe_in_frozen(tmp_path, monkeypatch):
    directory = tmp_path / "tesseract"
    (directory / "bin").mkdir(parents=True)
    (directory / "bin" / "tesseract.exe").write_text("x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert tools_setup.bundled_tesseract_path() == directory / "bin" / "tesseract.exe"
