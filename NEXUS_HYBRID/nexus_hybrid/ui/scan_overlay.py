from __future__ import annotations

from dataclasses import dataclass
from typing import List

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication, QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from nexus_hybrid.core.scanning import ScanModel


@dataclass(frozen=True)
class ScanAction:
    key: str
    label: str
    hint: str = ""


SELECTED = "background:#15558a;border:5px solid #9ddcff;color:#ffffff;"
NORMAL = "background:#16232e;border:2px solid #35506a;color:#e8f1f8;"


class ScanOverlay(QWidget):
    """Full-screen grid that walks through big choices automatically.

    One key (Space or Enter) picks the highlighted item, arrows move by hand,
    Escape cancels. Nothing needs a mouse.
    """

    chosen = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, actions: List[ScanAction], parent: QWidget | None = None) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.actions = list(actions)
        self.model = ScanModel(len(self.actions))
        self._buttons: List[QPushButton] = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._columns = 3
        self._build()

    def _build(self) -> None:
        self.setStyleSheet("ScanOverlay { background: rgba(6, 11, 16, 245); }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 34, 40, 40)
        layout.setSpacing(18)

        self.heading = QLabel("Space / Enter = choose       Arrows = move       Esc = cancel")
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading.setStyleSheet("color:#bfe2f8;font-size:20pt;font-weight:600;")
        layout.addWidget(self.heading)

        self.grid = QGridLayout()
        self.grid.setSpacing(16)
        layout.addLayout(self.grid, 1)

        for i, action in enumerate(self.actions):
            btn = QPushButton(f"{action.label}\n{action.hint}" if action.hint else action.label)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setMinimumHeight(120)
            btn.setStyleSheet(NORMAL + "font-size:24pt;border-radius:16px;")
            btn.clicked.connect(lambda _=False, idx=i: self._choose(idx))
            self.grid.addWidget(btn, i // self._columns, i % self._columns)
            self._buttons.append(btn)

    def start(self, interval_ms: int = 1400, columns: int = 3) -> None:
        columns = max(1, min(5, int(columns)))
        if columns != self._columns:
            self._columns = columns
            while self.grid.count():
                item = self.grid.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
            for i, btn in enumerate(self._buttons):
                self.grid.addWidget(btn, i // columns, i % columns)
        for c in range(5):
            self.grid.setColumnStretch(c, 1 if c < columns else 0)

        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.model.start()
        self._highlight()
        self._timer.start(max(400, int(interval_ms)))

    def stop(self) -> None:
        self._timer.stop()
        self.model.stop()
        self.close()

    # ---------- scanning ----------
    def _highlight(self) -> None:
        for i, btn in enumerate(self._buttons):
            active = self.model.active and i == self.model.index
            btn.setStyleSheet((SELECTED if active else NORMAL) + "font-size:24pt;border-radius:16px;")

    def _tick(self) -> None:
        if not self.model.active:
            return
        self.model.advance()
        self._highlight()

    def _choose(self, index: int) -> None:
        if 0 <= index < len(self.actions):
            self._timer.stop()
            self.model.stop()
            self.chosen.emit(self.actions[index].key)
            self.close()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._choose(self.model.index)
            return
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_Tab):
            self.model.advance()
            self._highlight()
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.model.back()
            self._highlight()
            return
        if key == Qt.Key.Key_Escape:
            self._timer.stop()
            self.model.stop()
            self.cancelled.emit()
            self.close()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._timer.isActive():
            self._timer.stop()
        super().closeEvent(event)
