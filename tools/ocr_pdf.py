"""Command-line entry point for the optional NEXUS ACCESS PDF OCR tool."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.pdf_ocr import make_searchable_pdf


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a searchable copy of a scanned PDF using local OCRmyPDF."
    )
    parser.add_argument("input_pdf", help="Source PDF (will not be modified)")
    parser.add_argument("output_pdf", help="New searchable PDF path")
    parser.add_argument(
        "--languages", default="eng",
        help="Tesseract language codes, e.g. eng or bos+hrv+srp_latn+eng",
    )
    parser.add_argument(
        "--force-ocr", action="store_true",
        help="Rasterize and OCR every page, including pages that already contain text",
    )
    args = parser.parse_args()
    result = make_searchable_pdf(
        args.input_pdf,
        args.output_pdf,
        languages=args.languages,
        force_ocr=args.force_ocr,
    )
    print(result.message)
    if result.ok:
        print(f"Output: {result.output_path}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
