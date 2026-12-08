"""Small live preview of what the built-in head tracker sees.

Calibration used to be blind: the tracker could be running while showing
nothing, so "it does nothing" was impossible to diagnose. This widget paints
the camera picture with the detected face box and the calibrated neutral point,
so a missing face, bad lighting or a wrong neutral are all visible at a glance.
"""

from __future__ import annotations

from typing import Optional, Tuple

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import QWidget

IDLE_TEXT = "Camera tracker is off - press Start camera tracker to see the picture."


class CameraPreview(QWidget):
    """Paints the latest tracker still plus the face box and neutral marker."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        # Never steal focus: the preview is purely informational.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("Camera preview: what the head tracker sees")
        self.setMinimumSize(260, 195)
        self.setMaximumSize(420, 315)
        self._image: Optional[QImage] = None
        self._face: Optional[Tuple[float, float, float, float]] = None
        self._neutral: Optional[Tuple[float, float]] = None
        self._message = IDLE_TEXT

    # ---------- data in ----------
    def update_preview(self, preview: dict) -> None:
        if not preview:
            self.clear()
            return
        width = int(preview.get("width", 0) or 0)
        height = int(preview.get("height", 0) or 0)
        data = preview.get("data") or b""
        if width <= 0 or height <= 0 or not data:
            self.clear()
            return
        image = QImage(data, width, height, width * 3, QImage.Format.Format_RGB888)
        if image.isNull():
            self.clear()
            return
        self._image = image.copy()  # own the buffer, the tracker keeps reusing its own
        self._face = preview.get("face")
        self._neutral = preview.get("neutral")
        self._message = "Face found" if self._face else "No face detected - move into view"
        self.update()

    def clear(self) -> None:
        self._image = None
        self._face = None
        self._neutral = None
        self._message = IDLE_TEXT
        self.update()

    # ---------- painting ----------
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0B1620"))
        area = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor("#223A52"), 1))
        painter.drawRoundedRect(QRectF(area), 8, 8)

        if self._image is None:
            painter.setPen(QColor("#7E93A5"))
            # Follow the app's own font, so large text and profile fonts apply here too.
            font = self.font()
            font.setPointSize(9)
            painter.setFont(font)
            painter.drawText(
                area.adjusted(12, 12, -12, -12),
                int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
                self._message,
            )
            return

        size = self._image.size()
        size.scale(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        left = area.x() + (area.width() - size.width()) // 2
        top = area.y() + (area.height() - size.height()) // 2
        target = QRect(left, top, size.width(), size.height())
        painter.drawImage(target, self._image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        scale = size.width() / float(max(1, self._image.width()))

        if self._face:
            fx, fy, fw, fh = self._face
            rect = QRectF(
                left + fx * scale,
                top + fy * scale,
                max(2.0, fw * scale),
                max(2.0, fh * scale),
            )
            painter.setPen(QPen(QColor("#3BE07A"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)

        if self._neutral is not None:
            nx = left + self._neutral[0] * scale
            ny = top + self._neutral[1] * scale
            painter.setPen(QPen(QColor("#5FD8FF"), 2))
            painter.drawLine(QPointF(nx - 8, ny), QPointF(nx + 8, ny))
            painter.drawLine(QPointF(nx, ny - 8), QPointF(nx, ny + 8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(nx - 11, ny - 11, 22, 22))

        label = "face found" if self._face else "no face"
        strip = QRect(target.x(), target.bottom() - 20, target.width(), 20)
        painter.fillRect(strip, QColor(0, 0, 0, 150))
        painter.setPen(QColor("#E9F1F8"))
        font = self.font()
        font.setPointSize(8)
        painter.setFont(font)
        painter.drawText(strip.adjusted(6, 0, -6, 0), int(Qt.AlignmentFlag.AlignVCenter), label)
        if self._neutral is not None:
            painter.setPen(QColor("#5FD8FF"))
            painter.drawText(
                strip.adjusted(6, 0, -6, 0),
                int(Qt.AlignmentFlag.AlignVCenter) | int(Qt.AlignmentFlag.AlignRight),
                "neutral",
            )
