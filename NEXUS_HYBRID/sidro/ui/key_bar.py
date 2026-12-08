"""Floating navigation keys that never steal focus from the target app."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from sidro.ui.helper_window import HelperWindow
from sidro.ui.pointer_assist import PointerAssist

KEYS = [
    ("Tab", "tab"),
    ("⇧ Tab", "shift+tab"),
    ("Enter", "enter"),
    ("Space", "space"),
    ("Esc", "esc"),
    ("←", "left"),
    ("→", "right"),
    ("↑", "up"),
    ("↓", "down"),
]

# Symbols alone are read as punctuation, so name them for a screen reader.
SPOKEN = {
    "⇧ Tab": "Shift Tab",
    "←": "Left arrow",
    "→": "Right arrow",
    "↑": "Up arrow",
    "↓": "Down arrow",
    "Esc": "Escape",
}


class KeyBar(HelperWindow):
    """Big keys for moving through any app without touching its UI."""

    def __init__(self, pointer: PointerAssist, font_pt: int = 16) -> None:
        super().__init__("Navigation keys - these go to the app you were using", (40, 30))
        self.pointer = pointer
        self._build(font_pt)

    def _build(self, font_pt: int) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 12)
        outer.setSpacing(6)
        outer.addLayout(self.title_row())

        row = QHBoxLayout()
        row.setSpacing(6)
        for label, key in KEYS:
            btn = QPushButton(label)
            btn.setAccessibleName(SPOKEN.get(label, label))
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setMinimumSize(74, 56)
            btn.clicked.connect(lambda _=False, k=key: self._send(k))
            row.addWidget(btn)
        outer.addLayout(row)

        self.status = QLabel("")
        self.status.setObjectName("HelperStatus")
        outer.addWidget(self.status)

        self.setStyleSheet(
            f"""
            QWidget#HelperWindow {{ background: #0A0F16; border: 2px solid #2B465C; border-radius: 14px; }}
            QLabel#HelperTitle {{ color: #E9F1F8; font-size: {max(10, font_pt // 2)}pt; font-weight: 700; }}
            QLabel#HelperStatus {{ color: #9FB3C4; font-size: 10pt; }}
            QPushButton {{ background: #13202E; color: #E9F1F8; border: 1px solid #2B465C;
                          border-radius: 11px; font-size: {font_pt}pt; }}
            QPushButton:hover {{ background: #18293A; border-color: #3E6C8C; }}
            QPushButton:pressed {{ background: #17405E; border-color: #9AD6FF; }}
            """
        )
        self.resize(860, 128)

    def _send(self, key: str) -> None:
        ok, msg = self.pointer.send_key(key)
        self.status.setText("" if ok else msg)
