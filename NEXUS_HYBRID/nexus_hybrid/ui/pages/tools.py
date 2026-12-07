"""External tools page: detected optional helpers and the actions that use them."""

from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QTextEdit

from nexus_hybrid.ui.widgets import action_button, page, section


def build_tools_page(win):
    scroll, layout = page(
        "External tools",
        "Optional programs this app can use - OCR, offline speech, screen readers, keyboard remapping. "
        "Nothing is installed or started without you.",
    )
    row = QHBoxLayout()
    row.addWidget(action_button("Rescan tools", win._refresh_tools, True))
    row.addWidget(action_button("Open the project page of the selected tool", win.open_tool_repo))
    layout.addLayout(row)

    win.tools_list = QListWidget()
    win.tools_list.currentItemChanged.connect(win._show_tool)
    layout.addWidget(win.tools_list, 1)

    win.tool_detail = QTextEdit()
    win.tool_detail.setReadOnly(True)
    win.tool_detail.setMaximumHeight(160)
    layout.addWidget(win.tool_detail)

    section(layout, "Actions that use the tools above")
    action_row = QHBoxLayout()
    action_row.addWidget(action_button("OCR an image and read it", win.run_ocr_image))
    action_row.addWidget(action_button("OCR a PDF (OCRmyPDF)", win.run_ocr_pdf))
    layout.addLayout(action_row)
    win.tool_output = QTextEdit()
    win.tool_output.setReadOnly(True)
    win.tool_output.setMaximumHeight(110)
    win.tool_output.setPlaceholderText("Tool output appears here...")
    layout.addWidget(win.tool_output)
    return scroll
