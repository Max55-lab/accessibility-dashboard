"""Shared plumbing for the floating helper windows.

Both the big keyboard and the navigation key bar are frameless, always on top
and must never take focus from the app the user is working in. Dragging by the
title row is the same in both, so it lives here once.
"""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

NO_FOCUS_WINDOW = (
    Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
    | Qt.WindowType.Tool
    | Qt.WindowType.WindowDoesNotAcceptFocus
)


class HelperWindow(QWidget):
    def __init__(self, title: str, close_size: tuple[int, int] = (44, 36)) -> None:
        super().__init__(None, NO_FOCUS_WINDOW)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("HelperWindow")
        self.setWindowTitle(title)
        self._drag_offset: Optional[QPoint] = None

        self.heading = QLabel(title)
        self.heading.setObjectName("HelperTitle")
        self.close_button = QPushButton("✕")
        self.close_button.setFixedSize(*close_size)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.clicked.connect(self.close)

    def title_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(self.heading, 1)
        row.addWidget(self.close_button)
        return row

    def show_without_focus(self) -> None:
        self.show()
        self.raise_()

    # ---------- frameless drag ----------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
