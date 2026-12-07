"""Read aloud page: speech controls, steering and the last thing that was read."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSlider, QTextEdit

from nexus_hybrid.ui.widgets import action_button, hint, page, section


def build_reading_page(win):
    scroll, layout = page(
        "Read aloud",
        "Spoken by a voice on this computer. Nothing is uploaded anywhere.",
    )
    row = QHBoxLayout()
    row.addWidget(action_button("Read what I copied", win.read_clipboard, True))
    row.addWidget(action_button("Test the voice", win.test_speech))
    row.addWidget(action_button("Stop speaking", win.stop_speech))
    layout.addLayout(row)

    win.rate_label = QLabel("")
    win.rate_label.setObjectName("Muted")
    layout.addWidget(win.rate_label)
    win.rate_slider = QSlider(Qt.Orientation.Horizontal)
    win.rate_slider.setMinimum(100)
    win.rate_slider.setMaximum(280)
    win.rate_slider.valueChanged.connect(win._on_rate_changed)
    layout.addWidget(win.rate_slider)

    section(layout, "Steer through long text")
    steer_row = QHBoxLayout()
    steer_row.addWidget(action_button("Next sentence", win.read_next_sentence, True))
    steer_row.addWidget(action_button("Repeat sentence", win.read_current_sentence))
    steer_row.addWidget(action_button("Previous sentence", win.read_previous_sentence))
    layout.addLayout(steer_row)
    win.read_position = QLabel(win.reader.position())
    win.read_position.setObjectName("Muted")
    win.read_position.setWordWrap(True)
    layout.addWidget(win.read_position)
    hint(layout, "One sentence at a time, so nothing runs past you. Repeat as often as you like.")

    layout.addWidget(action_button("Read the buttons of the app in front (3 second wait)", win.read_front_app))

    section(layout, "Read a window with OCR")
    ocr_row = QHBoxLayout()
    win.ocr_window_combo = QComboBox()
    win.ocr_window_combo.setAccessibleName("Window to read with OCR")
    win.ocr_window_combo.setPlaceholderText("Refresh the list, then pick a window")
    ocr_row.addWidget(win.ocr_window_combo, 1)
    ocr_row.addWidget(action_button("Refresh window list", win.refresh_ocr_windows))
    layout.addLayout(ocr_row)
    layout.addWidget(
        action_button("Read the chosen window with OCR (needs Tesseract)", win.read_screen, True)
    )
    win.ocr_status = QLabel("Refresh to list the other windows this computer has open.")
    win.ocr_status.setObjectName("Muted")
    win.ocr_status.setWordWrap(True)
    layout.addWidget(win.ocr_status)
    hint(
        layout,
        "Only the window you pick is photographed, and NEXUS's own window never appears in the list, "
        "so your other windows are not read by accident. The front-app button speaks a window's "
        "accessible controls instead. Both depend on the other tools being installed, and many apps "
        "expose little.",
    )

    section(layout, "What was last read")
    win.read_view = QTextEdit()
    win.read_view.setReadOnly(True)
    layout.addWidget(win.read_view, 1)
    return scroll
