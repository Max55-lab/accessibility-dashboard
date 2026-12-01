"""System-level pages: history, evaluation, health and a practice area.

These pages are not adapters -- they are views over the shared services that
``main.py`` registers.  Keeping them separate means a user can inspect what the
assistive modules did even when every module is stopped.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class MetricsChart(QWidget):
    """Small QPainter bar chart; deliberately avoids a QtCharts dependency.

    The widget is read-only and exposes an accessible name so screen-reader
    users get the same information through the tool tip and status labels.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.labels: list[str] = []
        self.values: list[int] = []
        self.setAccessibleName("Input mix chart")
        self.setToolTip("Voice, gaze, switch, successful actions and errors")
        self.setMinimumHeight(150)

    def set_data(self, labels: list[str], values: list[int]) -> None:
        self.labels = [str(label) for label in labels]
        self.values = [max(0, int(value)) for value in values]
        self.update()

    def paintEvent(self, event: Any) -> None:  # pragma: no cover - pure drawing
        from PyQt6.QtGui import QPainter

        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#141a22"))
        if not self.values:
            painter.setPen(QColor("#9aa7b4"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No activity recorded yet")
            painter.end()
            return
        pen_color = QColor("#6ee7a8")
        text_color = QColor("#dbe4ee")
        painter.setPen(text_color)
        area = self.rect().adjusted(8, 8, -8, -28)
        baseline = area.bottom()
        maximum = max(self.values + [1])
        slot = max(1, area.width() // len(self.values))
        bar_width = max(8, int(slot * 0.6))
        for index, value in enumerate(self.values):
            height = max(1, int((area.height() - 6) * value / maximum))
            left = area.left() + index * slot + (slot - bar_width) // 2
            painter.fillRect(left, baseline - height, bar_width, height, pen_color)
            label = self.labels[index] if index < len(self.labels) else str(index)
            painter.drawText(left - 4, baseline + 17, bar_width + 8, 16,
                             Qt.AlignmentFlag.AlignCenter, label[:10])
            painter.drawText(left - 4, baseline - height - 16, bar_width + 8, 14,
                             Qt.AlignmentFlag.AlignCenter, str(value))
        painter.end()


class HistoryPanel(QWidget):
    """Shared undo/redo log plus the three evaluation metrics."""

    def __init__(self, bus: Any, history: Any, metrics: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.history = history
        self.metrics = metrics

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("History & evaluation")
        title.setObjectName("panelTitle")
        root.addWidget(title)
        hint = QLabel(
            "Every action from every module is recorded here. Undo reverses the last "
            "action regardless of whether Voice, Eye or Switch produced it."
        )
        hint.setObjectName("panelDescription")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Action history")
        self.table.setHorizontalHeaderLabels(["Time", "Action", "Module", "Reversible"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.table, 1)

        self.chart = MetricsChart(self)
        root.addWidget(self.chart)
        timeline_row = QHBoxLayout()
        timeline_row.addWidget(QLabel("Task timeline"))
        self.timeline_slider = QSlider(Qt.Orientation.Horizontal)
        self.timeline_slider.setAccessibleName("Task replay position")
        self.timeline_slider.setRange(0, 0)
        self.timeline_slider.valueChanged.connect(self._on_timeline)
        timeline_row.addWidget(self.timeline_slider, 1)
        self.timeline_label = QLabel("No recorded tasks yet")
        timeline_row.addWidget(self.timeline_label)
        holder_timeline = QWidget()
        holder_timeline.setLayout(timeline_row)
        root.addWidget(holder_timeline)
        self._timeline_events: list[Dict[str, Any]] = []

        row = QHBoxLayout()
        for text, handler in (
            ("Undo (Alt+Z)", lambda: history.undo()),
            ("Redo", lambda: history.redo()),
            ("Clear log", lambda: (history.clear(), self.refresh())),
            ("Start task", lambda: metrics.start_task("task")),
            ("Finish task", lambda: (metrics.finish_task(), self.refresh())),
            ("Refresh", self.refresh),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            row.addWidget(button)
        holder = QWidget()
        holder.setLayout(row)
        root.addWidget(holder)

        self.report = QLabel("")
        self.report.setWordWrap(True)
        self.report.setObjectName("panelDescription")
        root.addWidget(self.report)
        self.refresh()

    def refresh(self) -> None:
        records = self.history.recent(40)
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            stamp = time.strftime("%H:%M:%S", time.localtime(float(record.get("timestamp", 0))))
            values = (
                stamp,
                str(record.get("description", "")),
                str(record.get("module", "")),
                "yes" if record.get("reversible") else "no",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        chart = self.metrics.chart_data()
        self.chart.set_data(list(chart.get("labels", [])), list(chart.get("values", [])))
        self._timeline_events = list(self.metrics.timeline())
        self.timeline_slider.blockSignals(True)
        self.timeline_slider.setRange(0, max(0, len(self._timeline_events) - 1))
        self.timeline_slider.setValue(max(0, len(self._timeline_events) - 1))
        self.timeline_slider.blockSignals(False)
        self._on_timeline(self.timeline_slider.value())
        self.report.setText(self.metrics.report())

    def _on_timeline(self, index: int) -> None:
        if not self._timeline_events:
            self.timeline_label.setText("No recorded tasks yet")
            return
        position = max(0, min(int(index), len(self._timeline_events) - 1))
        event = self._timeline_events[position]
        self.timeline_label.setText(
            f"{position + 1}/{len(self._timeline_events)} · "
            f"{event.get('label', 'task')} · {float(event.get('seconds', 0)):.2f} s"
        )


class HealthPanel(QWidget):
    """Live health of modules, OS backends, displays and services."""

    def __init__(
        self,
        bus: Any,
        manager: Any,
        hotkeys: Any,
        config: Dict[str, Any],
        services: Dict[str, Any],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.bus = bus
        self.manager = manager
        self.hotkeys = hotkeys
        self.config = config
        self.services = services

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("System health")
        title.setObjectName("panelTitle")
        root.addWidget(title)

        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Module health checks")
        self.table.setHorizontalHeaderLabels(["Module", "State", "Health", "Capabilities"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.table, 1)

        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setObjectName("panelDescription")
        root.addWidget(self.details)

        row = QHBoxLayout()
        refresh = QPushButton("Refresh now")
        refresh.clicked.connect(self.refresh)
        reload_plugins = QPushButton("Reload plugins")
        reload_plugins.setToolTip("Load adapters installed after the dashboard was started")
        reload_plugins.clicked.connect(self._reload_plugins)
        row.addWidget(refresh)
        row.addWidget(reload_plugins)
        holder = QWidget()
        holder.setLayout(row)
        root.addWidget(holder)

        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def refresh(self) -> None:
        modules = list(self.manager.all())
        self.table.setRowCount(len(modules))
        for row, module in enumerate(modules):
            try:
                health = module.health()
            except Exception as exc:  # a broken plugin must not break the page
                health = {"healthy": False, "details": str(exc), "capabilities": []}
            values = (
                module.display_name,
                module.state.value.upper(),
                "OK — " + str(health.get("details", "")) if health.get("healthy") else str(health.get("details", "")),
                ", ".join(health.get("capabilities", [])),
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))

        from core.display import display_summary

        display = display_summary()
        idle = self.services.get("idle_monitor")
        conflicts = self.hotkeys.conflicts()
        lines = [
            f"Displays: {display['count']} (virtual {display['virtual']['width']}×{display['virtual']['height']})",
            f"Global hotkeys: {'available' if self.hotkeys.available else 'fallback only'}",
            f"Hotkey conflicts: {len(conflicts)}" + (f" — {conflicts}" if conflicts else ""),
            f"Idle monitor: {'idle' if idle is not None and idle.idle else 'active'}",
            f"Log file: accessibility_dashboard.log",
        ]
        app_bridge = self.manager.get("app_bridge")
        if app_bridge is not None:
            lines.append(f"Application inventory: {len(app_bridge.apps())} programs")
        profiles = self.services.get("context_profiles")
        if profiles is not None:
            lines.append(
                "Context profile: "
                + (profiles.current_app or "none")
                + (f" (saved: {profiles.match(profiles.current_app)})" if profiles.current_app else "")
            )
        lines.append(
            "Idle power saving: "
            + ("on" if self.config.get("general", {}).get("pause_heavy_on_idle") else "off")
        )
        self.details.setText("\n".join(lines))

    def _reload_plugins(self) -> None:
        added = self.manager.reload_plugins()
        message = (
            f"Loaded new plugins: {', '.join(added)}" if added else "No new plugins found"
        )
        self.bus.publish("reader.say", {"text": message})
        self.refresh()

    def closeEvent(self, event: Any) -> None:  # pragma: no cover - GUI lifecycle
        self._timer.stop()
        super().closeEvent(event)


class TrainingPanel(QWidget):
    """Safe practice area for first-time users (no destructive actions)."""

    def __init__(self, bus: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Training mode")
        title.setObjectName("panelTitle")
        root.addWidget(title)
        steps = QLabel(
            "1. Start Eye Tracking, then open Calibrate (5 points).\n"
            "2. Look at a button for 900 ms — the dwell bar fills and a click is sent.\n"
            "3. Start Voice Control and say: klikni, skroluj gore, pročitaj ekran.\n"
            "4. Start Screen Reader and press Read focused element.\n"
            "5. Start Switch Access and press Space until the wanted control is highlighted.\n"
            "6. Combine them: look at a control, then say 'klikni' to activate it immediately."
        )
        steps.setWordWrap(True)
        steps.setObjectName("panelDescription")
        root.addWidget(steps)

        row = QHBoxLayout()
        for text, topic, payload in (
            ("Test announcement", "reader.say", {"text": "Training mode ready."}),
            ("List controls", "ui.read_screen", {}),
            ("Refresh apps", "app.rescan", {}),
            ("Undo last action", "ui.undo", {}),
        ):
            button = QPushButton(text)
            button.clicked.connect(
                lambda checked=False, t=topic, p=payload: self.bus.publish(t, p)
            )
            row.addWidget(button)
        holder = QWidget()
        holder.setLayout(row)
        root.addWidget(holder)
        root.addStretch(1)
