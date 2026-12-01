"""Reusable configuration panel for any ``ModuleBase`` adapter.

Panels declare widgets through ``add_slider`` / ``add_check`` / etc.  The
generic ``current_settings()`` method collects values, so adding a new module
never requires changes to the main window.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.module_base import ModuleBase


class ModulePanel(QWidget):
    """Base panel: enable switch, start/stop, status and a settings form."""

    apply_requested = pyqtSignal(str, dict)
    start_requested = pyqtSignal(str)
    stop_requested = pyqtSignal(str)

    def __init__(self, module: ModuleBase, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.module = module
        self._getters: Dict[str, Callable[[], Any]] = {}
        self._sliders: Dict[str, tuple[Any, QLabel, int]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel(module.display_name)
        title.setObjectName("panelTitle")
        root.addWidget(title)
        description = QLabel(module.description)
        description.setObjectName("panelDescription")
        description.setWordWrap(True)
        root.addWidget(description)

        controls = QHBoxLayout()
        self.enable_check = QCheckBox("Enabled")
        self.enable_check.setChecked(module.enabled)
        controls.addWidget(self.enable_check)
        self.start_button = QPushButton("Start")
        self.start_button.setCheckable(True)
        self.start_button.clicked.connect(self._on_start_clicked)
        controls.addWidget(self.start_button)
        self.status_label = QLabel("Stopped")
        self.status_label.setObjectName("statusError")
        controls.addWidget(self.status_label, 1)
        root.addLayout(controls)

        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        root.addLayout(self.form)

        self.apply_button = QPushButton("Apply settings")
        self.apply_button.clicked.connect(self._on_apply)
        root.addWidget(self.apply_button)
        root.addStretch(1)

    # ------------------------------------------------------------------
    # Widget helpers used by concrete panels
    # ------------------------------------------------------------------
    def add_slider(
        self,
        key: str,
        label: str,
        minimum: int,
        maximum: int,
        value: float,
        scale: int = 1,
        suffix: str = "",
    ) -> Any:
        from PyQt6.QtWidgets import QSlider

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(int(minimum * scale), int(maximum * scale))
        slider.setValue(int(round(value * scale)))
        readout = QLabel(self._format_slider(slider.value(), scale, suffix))
        slider.valueChanged.connect(
            lambda v: readout.setText(self._format_slider(v, scale, suffix))
        )
        row = QHBoxLayout()
        row.addWidget(slider, 1)
        row.addWidget(readout)
        container = QWidget()
        container.setLayout(row)
        self.form.addRow(label, container)
        self._getters[key] = lambda s=slider, sc=scale: s.value() / sc
        self._sliders[key] = (slider, readout, scale)
        return slider

    @staticmethod
    def _format_slider(value: int, scale: int, suffix: str) -> str:
        number = value / scale
        return f"{number:g}{suffix}"

    def add_spin(
        self, key: str, label: str, minimum: int, maximum: int, value: int, suffix: str = ""
    ) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setValue(int(value))
        if suffix:
            spin.setSuffix(" " + suffix)
        self.form.addRow(label, spin)
        self._getters[key] = spin.value
        return spin

    def add_combo(self, key: str, label: str, items: list[str], current: str = "") -> QComboBox:
        combo = QComboBox()
        combo.addItems(items)
        if current in items:
            combo.setCurrentText(current)
        self.form.addRow(label, combo)
        self._getters[key] = combo.currentText
        return combo

    def add_check(self, key: str, label: str, checked: bool) -> QCheckBox:
        check = QCheckBox(label)
        check.setChecked(bool(checked))
        self.form.addRow("", check)
        self._getters[key] = check.isChecked
        return check

    def add_line(self, key: str, label: str, text: str = "") -> QLineEdit:
        line = QLineEdit(text)
        self.form.addRow(label, line)
        self._getters[key] = line.text
        return line

    def add_directory(self, key: str, label: str, text: str = "") -> QLineEdit:
        row = QHBoxLayout()
        line = QLineEdit(text)
        browse = QPushButton("Browse…")

        def pick() -> None:
            path = QFileDialog.getExistingDirectory(self, "Select model directory", line.text())
            if path:
                line.setText(path)

        browse.clicked.connect(pick)
        row.addWidget(line, 1)
        row.addWidget(browse)
        container = QWidget()
        container.setLayout(row)
        self.form.addRow(label, container)
        self._getters[key] = line.text
        return line

    def add_custom_row(self, label: str, widget: QWidget) -> None:
        self.form.addRow(label, widget)

    # ------------------------------------------------------------------
    def current_settings(self) -> Dict[str, Any]:
        settings = {key: getter() for key, getter in self._getters.items()}
        settings["enabled"] = self.enable_check.isChecked()
        return settings

    def set_status(self, state: str, message: str = "") -> None:
        self.status_label.setText(f"{state.upper()}" + (f" — {message}" if message else ""))
        self.status_label.setObjectName("statusOk" if state == "running" else "statusError")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        running = state == "running"
        if self.start_button.isChecked() != running:
            self.start_button.blockSignals(True)
            self.start_button.setChecked(running)
            self.start_button.blockSignals(False)
        self.start_button.setText("Stop" if running else "Start")

    # ------------------------------------------------------------------
    def _on_apply(self) -> None:
        settings = self.current_settings()
        self.module.settings.update(settings)
        self.apply_requested.emit(self.module.module_id, settings)

    def _on_start_clicked(self, checked: bool) -> None:
        if checked:
            self.start_requested.emit(self.module.module_id)
        else:
            self.stop_requested.emit(self.module.module_id)
