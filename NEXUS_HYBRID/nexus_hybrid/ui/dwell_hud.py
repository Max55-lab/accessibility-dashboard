from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget


class DwellHUD(QWidget):
    """Small click-through ring next to the cursor showing dwell progress."""

    SIZE = 120
    OFFSET = 26

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.resize(self.SIZE, self.SIZE)
        self._progress = 0.0

    def show_at(self, x: int, y: int, progress: float) -> None:
        self._progress = max(0.0, min(1.0, float(progress)))
        self.move(x + self.OFFSET, y + self.OFFSET)
        if not self.isVisible():
            self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(10, 10, self.SIZE - 20, self.SIZE - 20)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(8, 14, 20, 170))
        painter.drawEllipse(outer)

        painter.setBrush(QColor(140, 200, 255, 235))
        painter.drawEllipse(QRectF(self.SIZE / 2 - 5, self.SIZE / 2 - 5, 10, 10))

        pen = QPen(QColor(125, 200, 255, 240), 9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inner = outer.adjusted(9, 9, -9, -9)
        painter.drawArc(inner, 90 * 16, int(-360 * 16 * self._progress))
        painter.end()
