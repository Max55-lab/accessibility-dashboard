from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import pdf_ocr
from core.event_bus import EventBus
from core.ocr import OcrEngine
from modules.app_bridge import discovery
from modules.app_bridge.discovery import _extract_windows_executable
from tools import doctor


def test_windows_registry_value_must_resolve_to_existing_executable(tmp_path: Path) -> None:
    executable = tmp_path / "Example App.exe"
    executable.write_bytes(b"MZ")
    assert _extract_windows_executable(f'"{executable}",0') == str(executable)
    assert _extract_windows_executable(str(tmp_path)) == ""
    assert _extract_windows_executable(str(tmp_path / "missing.exe")) == ""


def test_windows_registry_value_with_arguments_extracts_executable(tmp_path: Path) -> None:
    executable = tmp_path / "Example.exe"
    executable.write_bytes(b"MZ")
    raw = f'"{executable}" --launch'
    assert _extract_windows_executable(raw) == str(executable)
    unquoted = f"{executable},0"
    assert _extract_windows_executable(unquoted) == str(executable)


def test_pdf_ocr_rejects_missing_input_and_source_overwrite(tmp_path: Path) -> None:
    missing = pdf_ocr.make_searchable_pdf(tmp_path / "missing.pdf", tmp_path / "out.pdf")
    assert not missing.ok
    source = tmp_path / "scan.pdf"
    source.write_bytes(b"%PDF-test")
    same = pdf_ocr.make_searchable_pdf(source, source)
    assert not same.ok
    assert "different" in same.message


def test_pdf_ocr_builds_safe_local_command_and_preserves_original(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "scan with spaces.pdf"
    target = tmp_path / "output with spaces.pdf"
    source.write_bytes(b"%PDF-test")
    monkeypatch.setattr(pdf_ocr, "ocrmypdf_available", lambda: True)
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"] = command
        seen["kwargs"] = kwargs
        Path(command[-1]).write_bytes(b"%PDF-searchable")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(pdf_ocr.subprocess, "run", fake_run)
    result = pdf_ocr.make_searchable_pdf(
        source, target, languages="bos+hrv+eng", rotate_pages=True, deskew=True
    )
    assert result.ok
    assert source.read_bytes() == b"%PDF-test"
    assert target.read_bytes() == b"%PDF-searchable"
    assert seen["kwargs"]["shell"] is False
    assert str(source) in seen["command"]
    assert "-l" in seen["command"]
    assert "bos+hrv+eng" in seen["command"]
    assert "--skip-text" in seen["command"]


def test_pdf_ocr_refuses_existing_output(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "scan.pdf"
    target = tmp_path / "existing.pdf"
    source.write_bytes(b"%PDF")
    target.write_bytes(b"%PDF")
    monkeypatch.setattr(pdf_ocr, "ocrmypdf_available", lambda: True)
    result = pdf_ocr.make_searchable_pdf(source, target)
    assert not result.ok
    assert "already exists" in result.message


def test_launch_fallback_passes_a_resolved_path_not_a_boolean(monkeypatch) -> None:
    app = discovery.DiscoveredApp("Example", "C:/definitely/missing/example.exe")
    calls = []

    def fake_popen(args, **kwargs):
        calls.append(list(args))
        if len(calls) == 1:
            raise OSError("missing executable")
        return object()

    monkeypatch.setattr(discovery.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(discovery, "_which_path", lambda name: r"C:\Tools\example.exe")

    ok, message = discovery.launch_app(app)

    assert ok is True
    assert calls[-1] == [r"C:\Tools\example.exe"]
    assert all(isinstance(part, str) for part in calls[-1])
    assert "PATH" in message


def test_doctor_python_range_accepts_current_releases() -> None:
    assert doctor.python_supported((3, 10, 0)) is True
    assert doctor.python_supported((3, 12, 0)) is True
    assert doctor.python_supported((3, 13, 0)) is True
    assert doctor.python_supported((3, 14, 0)) is True
    assert doctor.python_supported((3, 9, 0)) is False
    assert doctor.python_supported((3, 15, 0)) is False


@pytest.mark.skipif(
    not (OcrEngine.binary_available() and OcrEngine.module_available()),
    reason="Tesseract or pytesseract is not installed",
)
def test_local_ocr_recognizes_a_generated_image() -> None:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (640, 160), "white")
    ImageDraw.Draw(image).text((20, 50), "NEXUS ACCESS test 123", fill="black")
    words = OcrEngine(EventBus(), languages="eng").recognize(image)
    text = "".join(word.text for word in words).upper()
    assert "NEXUS" in text
    assert "123" in text


@pytest.mark.skipif(
    not (
        pdf_ocr.ocrmypdf_available()
        and OcrEngine.binary_available()
        and importlib.util.find_spec("img2pdf") is not None
        and importlib.util.find_spec("PIL") is not None
    ),
    reason="OCRmyPDF, Tesseract, img2pdf or Pillow is not installed",
)
def test_pdf_ocr_creates_a_searchable_pdf(tmp_path: Path) -> None:
    import img2pdf
    from PIL import Image, ImageDraw

    image_path = tmp_path / "scan.png"
    source = tmp_path / "scan.pdf"
    output = tmp_path / "searchable.pdf"
    image = Image.new("RGB", (1240, 1754), "white")
    ImageDraw.Draw(image).text((100, 300), "NEXUS ACCESS PDF OCR TEST", fill="black")
    image.save(image_path)
    source.write_bytes(img2pdf.convert(str(image_path)))

    result = pdf_ocr.make_searchable_pdf(
        source, output, languages="eng", timeout_seconds=180
    )

    assert result.ok, result.message
    assert output.exists()
    assert output.stat().st_size > 0
    assert source.read_bytes() != b""

