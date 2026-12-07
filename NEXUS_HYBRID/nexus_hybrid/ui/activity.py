"""Small animated activity indicator used while helpers run."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QWidget


class ActivityDots(QWidget):
    """Three dots that pulse while something is active.

    Motion is disabled automatically when the user asks for reduced motion in
    the display settings (``set_animated(False)`` keeps them static).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(46, 22)
        self._phase = 0
        self._animated = True
        self._timer = QTimer(self)
        self._timer.setInterval(140)
        self._timer.timeout.connect(self._tick)
        self._active = False

    def set_active(self, active: bool) -> None:
        self._active = active
        if active and self._animated:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        if not animated:
            self._timer.stop()
        elif self._active:
            self._timer.start()
        self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 1) % 3
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            lit = self._active and (i == self._phase or not self._animated)
            color = QColor(125, 200, 255, 235) if lit else QColor(60, 84, 102, 180)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(4 + i * 15, 8, 8, 8))
        painter.end()
