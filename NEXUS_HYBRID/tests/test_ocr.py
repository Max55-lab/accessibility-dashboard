from __future__ import annotations

import subprocess
from pathlib import Path
from unittest import mock

from sidro.core import ocr


def test_pick_language_english_only_when_not_bcs():
    assert ocr.pick_language(False, {"eng", "osd"}) == "eng"


def test_pick_language_prefers_bcs_languages_when_available():
    available = {"eng", "bos", "hrv", "srp_latn", "osd"}
    assert ocr.pick_language(True, available) == "bos+hrv+srp_latn+eng"


def test_pick_language_falls_back_to_installed_when_wanted_missing():
    # BCS requested but only German is installed -> use what exists.
    assert ocr.pick_language(True, {"deu", "eng"}) == "eng"


def test_pick_language_returns_eng_when_nothing_available():
    assert ocr.pick_language(False, set()) == "eng"


def test_resolve_tesseract_uses_bundled_first(tmp_path, monkeypatch):
    bundled = tmp_path / "tesseract" / "bin" / "tesseract.exe"
    bundled.parent.mkdir(parents=True)
    bundled.write_text("x")
    monkeypatch.setattr("sidro.core.tools_setup.bundled_tesseract_path", lambda: bundled)
    monkeypatch.setattr("sidro.core.tools_setup.tesseract_path", lambda: None)
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert ocr.resolve_tesseract() == str(bundled)


def test_resolve_tesseract_uses_downloaded_when_no_bundle(tmp_path, monkeypatch):
    downloaded = tmp_path / "tesseract.exe"
    downloaded.write_text("x")
    monkeypatch.setattr("sidro.core.tools_setup.bundled_tesseract_path", lambda: None)
    monkeypatch.setattr("sidro.core.tools_setup.tesseract_path", lambda: downloaded)
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert ocr.resolve_tesseract() == str(downloaded)


def test_resolve_tesseract_uses_path_when_no_local_copy(monkeypatch):
    monkeypatch.setattr("sidro.core.tools_setup.bundled_tesseract_path", lambda: None)
    monkeypatch.setattr("sidro.core.tools_setup.tesseract_path", lambda: None)
    monkeypatch.setattr("shutil.which", lambda name: "C:/fake/tesseract.exe")
    assert ocr.resolve_tesseract() == "C:/fake/tesseract.exe"


def test_resolve_tesseract_returns_none_when_nothing_found(monkeypatch):
    monkeypatch.setattr("sidro.core.tools_setup.bundled_tesseract_path", lambda: None)
    monkeypatch.setattr("sidro.core.tools_setup.tesseract_path", lambda: None)
    monkeypatch.setattr("shutil.which", lambda name: None)
    # Patch the standard locations by monkeypatching Path.is_file via resolve's checks.
    with mock.patch("pathlib.Path.is_file", return_value=False):
        assert ocr.resolve_tesseract() is None


def test_installed_languages_parses_list_langs_output(monkeypatch):
    fake = subprocess.CompletedProcess(
        args=[], returncode=0, stdout="List of available languages...\nosd\neng\nhrv\n", stderr=""
    )
    monkeypatch.setattr("subprocess.run", lambda *a, **k: fake)
    assert ocr.installed_languages("C:/fake/tesseract.exe") == {"eng", "hrv"}


def test_ocr_text_decodes_utf8_and_returns_text(monkeypatch):
    fake = subprocess.CompletedProcess(
        args=[], returncode=0, stdout="čćžšđ numbers\n", stderr=""
    )
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["encoding"] = kwargs.get("encoding")
        captured["errors"] = kwargs.get("errors")
        return fake

    monkeypatch.setattr("subprocess.run", fake_run)
    code, text = ocr.ocr_text("img.png", "C:/fake/tesseract.exe", "hrv+eng")
    assert code == 0
    assert text == "čćžšđ numbers"
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"
    assert "-l" in captured["cmd"]
    assert "hrv+eng" in captured["cmd"]


def test_ocr_text_returns_error_when_tesseract_missing(monkeypatch):
    monkeypatch.setattr("sidro.core.tools_setup.bundled_tesseract_path", lambda: None)
    monkeypatch.setattr("sidro.core.tools_setup.tesseract_path", lambda: None)
    monkeypatch.setattr("shutil.which", lambda name: None)
    with mock.patch("pathlib.Path.is_file", return_value=False):
        code, text = ocr.ocr_text("img.png", None, "eng")
    assert code == 1
    assert "not installed" in text.lower()


def test_ocr_text_returns_stderr_on_failure(monkeypatch):
    fake = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="Error: bad image")
    monkeypatch.setattr("subprocess.run", lambda *a, **k: fake)
    code, text = ocr.ocr_text("img.png", "C:/fake/tesseract.exe", "eng")
    assert code == 1
    assert "bad image" in text


def test_tesseract_available_reflects_resolve(monkeypatch):
    monkeypatch.setattr("sidro.core.ocr.resolve_tesseract", lambda: "C:/fake/tesseract.exe")
    assert ocr.tesseract_available() is True
    monkeypatch.setattr("sidro.core.ocr.resolve_tesseract", lambda: None)
    assert ocr.tesseract_available() is False
