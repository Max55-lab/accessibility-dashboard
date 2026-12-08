"""Tinted line icons for the navigation and the helper tiles.

The PNGs are Material Symbols, bundled with the app so the look does not depend
on emoji fonts (which differ on every operating system). Tinting happens at
runtime, so one asset serves the accent, muted and danger colours.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap

_DIR = Path(__file__).with_name("assets") / "icons"
_CACHE: dict[tuple[str, str, int, float], QIcon] = {}


def _dpr() -> float:
    try:
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        screen = app.primaryScreen() if app is not None else None
        if screen is not None:
            return max(1.0, float(screen.devicePixelRatio()))
    except Exception:
        pass
    return 1.0


def icon(name: str, color: str = "#8FD0FF", size: int = 20) -> QIcon:
    """A ``size`` px icon drawn in ``color``; cached per size and colour."""
    dpr = _dpr()
    key = (name, color, size, dpr)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached

    source = _DIR / f"{name}.png"
    pm = QPixmap(str(source))
    if pm.isNull():
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
    else:
        physical = max(1, int(round(size * dpr)))
        pm = pm.scaled(
            physical,
            physical,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter = QPainter(pm)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pm.rect(), QColor(color))
        painter.end()
        pm.setDevicePixelRatio(dpr)

    result = QIcon(pm)
    _CACHE[key] = result
    return result


def pixmap(name: str, color: str = "#8FD0FF", size: int = 20) -> QPixmap:
    return icon(name, color, size).pixmap(size, size)
