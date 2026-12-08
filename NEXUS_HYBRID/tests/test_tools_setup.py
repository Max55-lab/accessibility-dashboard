from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

from sidro.core import tools_setup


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


def test_bundled_tesseract_path_finds_exe_at_root_of_bundle(tmp_path, monkeypatch):
    directory = tmp_path / "tesseract"
    directory.mkdir(parents=True)
    (directory / "tesseract").write_text("x")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert tools_setup.bundled_tesseract_path() == directory / "tesseract"
