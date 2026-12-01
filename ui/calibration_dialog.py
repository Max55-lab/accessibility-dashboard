"""Five-point gaze calibration wizard.

The user looks at each highlighted target while the EyeTracker adapter
collects iris samples; when all five are captured a polynomial mapping is
fitted and persisted into ``config.json``.  Live camera preview and gaze
feedback are delivered over the bus, never by touching adapter internals from
the GUI thread.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.errors import AccessibilityError


class CalibrationDialog(QDialog):
    """Modal wizard driven by the five targets in ``FIVE_POINTS``."""

    calibration_complete = pyqtSignal(bool)
    _frame_signal = pyqtSignal(object)
    _gaze_signal = pyqtSignal(dict)
    _progress_signal = pyqtSignal(dict)

    def __init__(self, eye_module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.eye = eye_module
        self.bus = eye_module.bus
        self.session: Any = None
        self.current_point = 0
        self.setWindowTitle("Eye Tracking Calibration")
        self.setMinimumSize(900, 560)

        root = QVBoxLayout(self)
        instructions = QLabel(
            "Sit 40–70 cm from the webcam. Keep your head still and look at each "
            "highlighted dot. Press Space or click Capture when ready."
        )
        instructions.setWordWrap(True)
        root.addWidget(instructions)

        content = QHBoxLayout()
        self.preview = QLabel("Camera preview unavailable")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(480, 360)
        preview_frame = QFrame()
        preview_frame.setObjectName("previewFrame")
        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.addWidget(self.preview)
        content.addWidget(preview_frame, 1)

        target_column = QVBoxLayout()
        target_column.addWidget(QLabel("Look at the marked target:"))
        grid = QGridLayout()
        self.target_buttons = []
        positions = ((0, 1), (1, 0), (1, 1), (1, 2), (2, 1))
        for i, (row, col) in enumerate(positions):
            button = QPushButton(str(i + 1))
            button.setAccessibleName(f"Calibration point {i + 1}")
            button.setToolTip(f"Look at point {i + 1}, then press Space to capture")
            button.setCheckable(True)
            button.setMinimumSize(72, 72)
            button.setStyleSheet(
                "QPushButton { border-radius: 36px; border: 3px solid #4a9ae0; "
                "background: #1d2530; font-size: 18px; font-weight: 700; }"
                "QPushButton:checked { background: #ffcc66; color: #12161c; "
                "border-color: #ffe4a3; }"
            )
            button.clicked.connect(lambda checked=False, index=i: self.capture_point(index))
            grid.addWidget(button, row, col)
            self.target_buttons.append(button)
        targets_widget = QWidget()
        targets_widget.setLayout(grid)
        target_column.addWidget(targets_widget)
        self.progress_label = QLabel("Point 1 of 5 — 0/8 samples")
        target_column.addWidget(self.progress_label)
        self.gaze_label = QLabel("Gaze: —")
        target_column.addWidget(self.gaze_label)
        content.addLayout(target_column)
        root.addLayout(content, 1)

        buttons = QHBoxLayout()
        self.capture_button = QPushButton("Capture point (Space)")
        self.capture_button.clicked.connect(lambda: self.capture_point(self.current_point))
        buttons.addWidget(self.capture_button)
        self.finish_button = QPushButton("Finish & save")
        self.finish_button.setEnabled(False)
        self.finish_button.clicked.connect(self.finish)
        buttons.addWidget(self.finish_button)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        root.addLayout(buttons)
        from .accessibility import apply_accessibility

        apply_accessibility(self)

        # Route worker-thread bus events through Qt signals to this dialog.
        self._unsubscribers = (
            self.bus.subscribe("eye.frame", self._on_frame_bus),
            self.bus.subscribe("eye.gaze", self._on_gaze_bus),
            self.bus.subscribe("eye.calibration", self._on_progress_bus),
        )
        self._frame_signal.connect(self._show_frame)
        self._gaze_signal.connect(self._show_gaze)
        self._progress_signal.connect(self._show_progress)
        self._mark_target(0)
        try:
            self.session = self.eye.begin_calibration(5)
        except AccessibilityError as exc:
            self.progress_label.setText(str(exc))
            self.capture_button.setEnabled(False)

    # ------------------------------------------------------------------
    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Space:
            self.capture_point(self.current_point)
            event.accept()
        elif event.key() == Qt.Key.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)

    def _on_frame_bus(self, topic: str, payload: Any) -> None:
        self._frame_signal.emit(payload)

    def _on_gaze_bus(self, topic: str, payload: Any) -> None:
        self._gaze_signal.emit(payload)

    def _on_progress_bus(self, topic: str, payload: Any) -> None:
        self._progress_signal.emit(payload)

    def _show_frame(self, frame: Any) -> None:
        try:
            height, width, channels = frame.shape
            if channels == 3:
                image = QImage(frame.data, width, height, 3 * width, QImage.Format.Format_BGR888)
            else:
                return
            pixmap = QPixmap.fromImage(image.copy())
            self.preview.setPixmap(
                pixmap.scaled(
                    self.preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        except Exception:  # pragma: no cover - frame format may vary
            pass

    def _show_gaze(self, payload: Dict[str, Any]) -> None:
        self.gaze_label.setText(
            f"Gaze: ({payload.get('x', 0):.2f}, {payload.get('y', 0):.2f})  "
            f"face: {'yes' if payload.get('face') else 'no'}"
        )

    def _show_progress(self, payload: Dict[str, Any]) -> None:
        if payload.get("point") == self.current_point:
            self.progress_label.setText(
                f"Point {self.current_point + 1} of 5 — "
                f"{payload.get('samples', 0)}/{payload.get('required', 8)} samples"
            )

    # ------------------------------------------------------------------
    def _mark_target(self, index: int) -> None:
        for i, button in enumerate(self.target_buttons):
            button.setChecked(i == index)

    def capture_point(self, index: int) -> None:
        if self.session is None:
            return
        self.current_point = index
        self._mark_target(index)
        self.capture_button.setEnabled(False)
        try:
            count = self.eye.capture_calibration_point(index)
        except AccessibilityError as exc:
            self.progress_label.setText(str(exc))
            self.capture_button.setEnabled(True)
            return
        required = self.session.min_samples
        self.progress_label.setText(f"Point {index + 1} of 5 — {count}/{required} samples")
        self.capture_button.setEnabled(True)
        if count < required:
            return
        if index + 1 < len(self.session.targets):
            self.current_point = index + 1
            self._mark_target(self.current_point)
        else:
            self.finish_button.setEnabled(True)
            self.progress_label.setText("All 5 points captured — click Finish & save.")

    def finish(self) -> None:
        try:
            self.eye.finish_calibration()
        except AccessibilityError as exc:
            self.progress_label.setText(str(exc))
            return
        self.calibration_complete.emit(True)
        self.accept()

    def closeEvent(self, event: Any) -> None:
        self.eye.cancel_calibration()
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self.bus.unsubscribe("eye.frame", self._on_frame_bus)
        super().closeEvent(event)
