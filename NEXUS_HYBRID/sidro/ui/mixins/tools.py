"""The external-tool list and the OCR actions that use those tools."""

from __future__ import annotations

import platform
import webbrowser
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFileDialog, QListWidgetItem

from sidro.core.diagnostics import all_ok, format_report, run_checks
from sidro.core.tools_registry import SYSTEM_LABELS, ToolStatus, scan as scan_tools


class ToolsMixin:
    """The external-tool list and the OCR actions that use those tools."""
    def _guided_system(self) -> str:
        """The system whose apps and tool hints this session talks about."""
        guide = self.os_guide.currentText()
        if guide in ("Windows", "macOS", "Linux"):
            return {"Windows": "Windows", "macOS": "Darwin", "Linux": "Linux"}[guide]
        return platform.system()

    def _refresh_tools(self) -> None:
        system = self._guided_system()
        label = SYSTEM_LABELS.get(system, system)
        self.tool_status = scan_tools(system)
        self.tools_list.clear()
        for status in self.tool_status:
            mark = "OK" if status.available else "--"
            item = QListWidgetItem(f"[{mark}] {status.entry.name}  -  {status.entry.purpose}")
            item.setData(Qt.ItemDataRole.UserRole, status)
            self.tools_list.addItem(item)
        found = sum(1 for s in self.tool_status if s.available)
        self.tools_list.setToolTip(f"{found} of {len(self.tool_status)} optional tools found for {label}")

    def _show_tool(self, current: Optional[QListWidgetItem], _previous=None) -> None:
        if current is None:
            return
        status = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(status, ToolStatus):
            return
        entry = status.entry
        self.tool_detail.setPlainText(
            f"{entry.name}\n"
            f"Status: {'found at ' + status.found_path if status.available else 'not installed'}\n"
            f"Project: {entry.repo}\n"
            f"Platforms: {entry.platforms}\n\n"
            f"What it is: {entry.purpose}\n"
            f"How SIDRO uses it: {entry.helps}"
        )

    def open_tool_repo(self) -> None:
        item = self.tools_list.currentItem()
        if item is None:
            return
        status = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(status, ToolStatus):
            webbrowser.open(status.entry.repo)

    def run_ocr_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select image for OCR", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff);;All files (*.*)"
        )
        if not path:
            return
        from sidro.core.ocr import resolve_tesseract, installed_languages, pick_language, ocr_text

        tess = resolve_tesseract()
        if tess is None:
            self.tool_output.setPlainText(
                "Tesseract is not installed. Install it from the External tools page or add it to PATH."
            )
            self._speak("OCR is not ready yet. Tesseract is not installed.")
            return
        bcs = False
        try:
            bcs = bool(self._is_bcs())
        except Exception:
            pass
        language = pick_language(bcs, installed_languages(tess))
        code, out = ocr_text(path, tess, language, timeout_s=120)
        self.tool_output.setPlainText(out or f"(no output, exit {code})")
        if code == 0 and out.strip():
            self.read_view.setPlainText(out)
            self._speak(out)
        else:
            self._speak("OCR did not work. Check that Tesseract is installed correctly.")

    def run_ocr_pdf(self) -> None:
        src, _ = QFileDialog.getOpenFileName(self, "Select PDF for OCRmyPDF", "", "PDF (*.pdf);;All files (*.*)")
        if not src:
            return
        dst, _ = QFileDialog.getSaveFileName(
            self, "Save OCR PDF as", str(Path(src).with_name(Path(src).stem + "_ocr.pdf")), "PDF (*.pdf)"
        )
        if not dst:
            return
        from sidro.core.integrations import run_command

        code, out = run_command(["ocrmypdf", "--skip-text", src, dst], timeout_s=300)
        self.tool_output.setPlainText(out or f"(no output, exit {code})")
        self.bus.publish("ocr.pdf", {"src": src, "dst": dst, "code": code})

    def run_self_test(self) -> None:
        checks = run_checks(adapter=self.adapter, speech=self.speech)
        report = format_report(checks)
        if hasattr(self, "selftest_view"):
            self.selftest_view.setPlainText(report)
        ok = all_ok(checks)
        self.bus.publish("selftest", {"ok": ok, "report": report})
        self._announce(
            "Self-test finished. Everything needed is ready."
            if ok
            else "Self-test finished. Some checks need attention - they are listed on the help page.",
            cue="done" if ok else "error",
        )
