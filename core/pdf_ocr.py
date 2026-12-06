"""Optional local OCR for scanned PDFs through OCRmyPDF.

The wrapper never uploads files. OCRmyPDF, Tesseract and their language packs
must be installed separately. The original PDF is never overwritten.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class PdfOcrResult:
    ok: bool
    input_path: str
    output_path: str
    message: str
    return_code: Optional[int] = None


def ocrmypdf_available() -> bool:
    return shutil.which("ocrmypdf") is not None


def make_searchable_pdf(
    input_path: str | Path,
    output_path: str | Path,
    *,
    languages: str = "eng",
    force_ocr: bool = False,
    rotate_pages: bool = True,
    deskew: bool = True,
    timeout_seconds: int = 3600,
) -> PdfOcrResult:
    """Create a searchable PDF with OCRmyPDF; never overwrite the source.

    ``languages`` is a Tesseract language expression such as ``eng`` or
    ``bos+hrv+srp_latn+eng``. Every output path is passed as a distinct process
    argument; no shell is used.
    """
    source = Path(input_path).expanduser().resolve()
    target = Path(output_path).expanduser().resolve()
    if not source.is_file():
        return PdfOcrResult(False, str(source), str(target), "Input PDF does not exist.")
    if source.suffix.casefold() != ".pdf" or target.suffix.casefold() != ".pdf":
        return PdfOcrResult(False, str(source), str(target), "Input and output must be PDF files.")
    if source == target:
        return PdfOcrResult(False, str(source), str(target), "Output must be different from the original PDF.")
    if target.exists():
        return PdfOcrResult(False, str(source), str(target), "Output already exists; choose another filename.")
    if not ocrmypdf_available():
        return PdfOcrResult(
            False, str(source), str(target),
            "OCRmyPDF is not installed or is not available on PATH."
        )
    language = str(languages or "eng").strip()
    if not language or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_+-" for ch in language):
        return PdfOcrResult(False, str(source), str(target), "Invalid OCR language expression.")

    target.parent.mkdir(parents=True, exist_ok=True)
    command = ["ocrmypdf", "--output-type", "pdf", "-l", language]
    command.append("--force-ocr" if force_ocr else "--skip-text")
    if rotate_pages:
        command.append("--rotate-pages")
    if deskew:
        command.append("--deskew")
    command.extend([str(source), str(target)])

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(30, int(timeout_seconds)),
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return PdfOcrResult(False, str(source), str(target), "OCR operation timed out.")
    except OSError as exc:
        return PdfOcrResult(False, str(source), str(target), f"Could not start OCRmyPDF: {exc}")

    if completed.returncode != 0 or not target.is_file():
        detail = (completed.stderr or completed.stdout or "OCRmyPDF did not create the output file.").strip()
        return PdfOcrResult(False, str(source), str(target), detail[-2000:], completed.returncode)

    return PdfOcrResult(
        True, str(source), str(target),
        "Searchable PDF created. OCR text may still require proofreading.",
        completed.returncode,
    )
