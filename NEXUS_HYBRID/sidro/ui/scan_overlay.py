from __future__ import annotations

from dataclasses import dataclass
from typing import List

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sidro.core.scanning import ScanModel


@dataclass(frozen=True)
class ScanAction:
    key: str
    label: str
    hint: str = ""


SELECTED = "background:#17405E;border:5px solid #9AD6FF;color:#ffffff;"
NORMAL = "background:#101B29;border:2px solid #2B465C;color:#E9F1F8;"
DEFAULT_HEADING = "Space / Enter = choose       Arrows = move       Esc = cancel"


class _ScanTile(QPushButton):
    """A tile that keeps Tab inside the grid so scanning stays in step.

    Tiles take the keyboard focus, so a screen reader reads the highlighted
    choice as the scan moves; Tab must advance the scan instead of jumping to
    the next button out of order.
    """

    def focusNextPrevChild(self, _forward: bool) -> bool:  # noqa: N802
        return False


class ScanOverlay(QWidget):
    """Full-screen grid that walks through big choices automatically.

    One key (Space or Enter) picks the highlighted item, arrows move by hand,
    Escape cancels. Nothing needs a mouse.
    """

    chosen = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(
        self,
        actions: List[ScanAction],
        parent: QWidget | None = None,
        heading: str = "",
        title: str = "One-key scanning",
    ) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(title)  # what a screen reader says when the grid opens
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.actions = list(actions)
        self.model = ScanModel(len(self.actions))
        self._buttons: List[QPushButton] = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._columns = 3
        self._font_pt = 24
        self.heading_text = heading or DEFAULT_HEADING
        self._build()

    def _build(self) -> None:
        self.setStyleSheet("ScanOverlay { background: rgba(10, 15, 22, 248); }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 34, 40, 40)
        layout.setSpacing(18)

        self.heading = QLabel(self.heading_text)
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading.setWordWrap(True)
        self.heading.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.heading.setStyleSheet("color:#8FD0FF;font-size:19pt;font-weight:600;")
        layout.addWidget(self.heading)

        self.grid = QGridLayout()
        self.grid.setSpacing(16)
        layout.addLayout(self.grid, 1)

        for i, action in enumerate(self.actions):
            # "&" is a mnemonic in button text: "Tutorial & help" would lose it.
            text = action.label.replace("&", "&&")
            if action.hint:
                text = f"{text}\n{action.hint}"
            btn = _ScanTile(text)
            btn.setAccessibleName(f"{action.label}. {action.hint}" if action.hint else action.label)
            btn.setMinimumHeight(120)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            btn.setStyleSheet(NORMAL + "font-size:24pt;border-radius:16px;")
            btn.clicked.connect(lambda _=False, idx=i: self._choose(idx))
            btn.installEventFilter(self)  # choose on key down, not key release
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

        # A long list (another app's buttons) still has to fit on one screen.
        rows = max(1, (len(self._buttons) + columns - 1) // columns)
        height = max(54, min(120, 760 // rows))
        self._font_pt = max(11, min(24, height // 5))
        for btn in self._buttons:
            btn.setMinimumHeight(height)
        self._highlight()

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
    def _style(self, active: bool) -> str:
        return (SELECTED if active else NORMAL) + f"font-size:{self._font_pt}pt;border-radius:16px;"

    def _highlight(self) -> None:
        for i, btn in enumerate(self._buttons):
            active = self.model.active and i == self.model.index
            btn.setStyleSheet(self._style(active))
        # Focus follows the scan, so NVDA reads each choice as it is reached.
        if self.model.active and 0 <= self.model.index < len(self._buttons):
            self._buttons[self.model.index].setFocus(Qt.FocusReason.OtherFocusReason)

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

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        """Tiles hold the focus for the screen reader; the keys stay ours.

        Choosing on key press matters: a switch user may hold the key across a
        scan step, and a button would otherwise activate whatever tile had the
        focus when the key was released.
        """
        if getattr(event, "type", None) and event.type() == QEvent.Type.KeyPress:
            if obj in self._buttons and self._handle_key(event.key()):
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._handle_key(event.key()):
            return
        super().keyPressEvent(event)

    def _handle_key(self, key) -> bool:
        """The one-key vocabulary, wherever the focus happens to be."""
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._choose(self.model.index)
            return True
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_Tab):
            self.model.advance()
            self._highlight()
            return True
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.model.back()
            self._highlight()
            return True
        if key == Qt.Key.Key_Escape:
            self._timer.stop()
            self.model.stop()
            self.cancelled.emit()
            self.close()
            return True
        return False

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._timer.isActive():
            self._timer.stop()
        super().closeEvent(event)
