from __future__ import annotations

from typing import List, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from nexus_hybrid.ui.helper_window import HelperWindow

KeySpec = Tuple[str, str, str, int]  # label, kind ("char"|"special"), value, span

COLUMNS = 12

# Symbols alone are read as punctuation, so name them for a screen reader.
SPOKEN = {
    "⌫": "Backspace",
    "←": "Left arrow",
    "→": "Right arrow",
    "↑": "Up arrow",
    "↓": "Down arrow",
    "Esc": "Escape",
    "Close": "Close the keyboard",
}

ROWS: List[List[KeySpec]] = [
    [(d, "char", d, 1) for d in "1234567890"] + [("⌫", "special", "backspace", 2)],
    [(c, "char", c, 1) for c in "qwertyuiop"] + [("Enter", "special", "enter", 2)],
    [(c, "char", c, 1) for c in "asdfghjkl"] + [("Shift", "toggle_shift", "", 1), ("Tab", "special", "tab", 2)],
    [(c, "char", c, 1) for c in "zxcvbnm"] + [(",", "char", ",", 1), (".", "char", ".", 1), ("?", "char", "?", 1), ("←", "special", "left", 1), ("→", "special", "right", 1)],
    [("space", "char", " ", 6), ("↑", "special", "up", 1), ("↓", "special", "down", 1), ("Esc", "special", "esc", 2), ("Close", "close", "", 2)],
]


class BigKeyboard(HelperWindow):
    """Large on-screen keyboard.

    It deliberately never takes keyboard focus, so each key press is sent to the
    application the user was working in.
    """

    def __init__(self, font_pt: int = 26) -> None:
        super().__init__("Big keyboard - keys type into the app you were using")
        self.dry_run = False
        self._controller_obj = None
        self._uppercase = False
        self._font_pt = font_pt
        self._letter_buttons: List[Tuple[QPushButton, str]] = []
        self._build()
        self.set_font_pt(font_pt)

    # ---------- construction ----------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 14)
        outer.setSpacing(8)
        outer.addLayout(self.title_row())

        grid = QGridLayout()
        grid.setSpacing(7)
        for c in range(COLUMNS):
            grid.setColumnStretch(c, 1)
        for r, row in enumerate(ROWS):
            col = 0
            for label, kind, value, span in row:
                btn = QPushButton(label)
                btn.setAccessibleName(SPOKEN.get(label, label))
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                btn.setMinimumHeight(54)
                if kind == "char" and len(value) == 1 and value.isalpha():
                    self._letter_buttons.append((btn, value))
                btn.clicked.connect(lambda _=False, k=kind, v=value: self._activate(k, v))
                grid.addWidget(btn, r, col, 1, span)
                col += span
        outer.addLayout(grid)

        self.status = QLabel("")
        self.status.setObjectName("HelperStatus")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)

        self._base_style = """
            QWidget#HelperWindow { background: #0d151d; border: 2px solid #3d5b73; border-radius: 14px; }
            QLabel#HelperTitle { color: #cfe6f8; font-weight: 600; }
            QLabel#HelperStatus { color: #8fb3cc; font-size: 10pt; }
            QPushButton { background: #1b2c3a; color: #f2f8fd; border: 2px solid #3c5871;
                          border-radius: 10px; }
            QPushButton:hover { background: #27445b; border-color: #8fd3ff; }
            QPushButton:pressed { background: #15558a; border-color: #b9e4ff; }
        """
        self.resize(1120, 470)
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.center().x() - self.width() // 2, area.bottom() - self.height() - 30)

    # ---------- api ----------
    def set_font_pt(self, pt: int) -> None:
        self._font_pt = max(12, int(pt))
        title_pt = max(11, self._font_pt // 2)
        self.setStyleSheet(
            self._base_style
            + f"\nQPushButton {{ font-size: {self._font_pt}pt; }}\n"
            + f"QLabel#HelperTitle {{ font-size: {title_pt}pt; }}"
        )

    # ---------- typing ----------
    def _controller(self):
        if self._controller_obj is not None:
            return self._controller_obj
        try:
            from pynput.keyboard import Controller  # type: ignore

            self._controller_obj = Controller()
        except Exception as exc:
            self.status.setText(f"Typing is unavailable: {exc}")
            self._controller_obj = None
        return self._controller_obj

    def _activate(self, kind: str, value: str) -> None:
        if kind == "close":
            self.close()
            return
        if kind == "toggle_shift":
            self._uppercase = not self._uppercase
            for btn, letter in self._letter_buttons:
                btn.setText(letter.upper() if self._uppercase else letter)
            self.status.setText("Shift on" if self._uppercase else "Shift off")
            return
        if self.dry_run:
            self.status.setText("Dry run: nothing was typed.")
            return

        kb = self._controller()
        if kb is None:
            return
        try:
            if kind == "char":
                text = value.upper() if self._uppercase and len(value) == 1 else value
                kb.type(text)
            else:
                from pynput.keyboard import Key  # type: ignore

                key = getattr(Key, value)
                kb.press(key)
                kb.release(key)
            self.status.setText("")
        except Exception as exc:
            self.status.setText(f"Could not send that key: {exc}")
