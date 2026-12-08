"""Cognitive support: focus mode, Pomodoro timer, task checklist, break reminders.

Designed for people with ADHD, autism, dyslexia and other cognitive
differences. Every feature is optional and lives on the \"Cognitive support\"
page; nothing is forced on.
"""

from __future__ import annotations

import time
from typing import List

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QSpinBox


class CognitiveMixin:
    """Focus mode, Pomodoro timer, task checklist and break reminders."""

    # ------------------------------------------------------------------
    # Focus mode: hide distractions, simplify the window
    # ------------------------------------------------------------------
    def _init_cognitive_state(self) -> None:
        self._focus_mode = False
        self._pomodoro_timer: QTimer | None = None
        self._pomodoro_phase = "work"  # "work" or "break"
        self._pomodoro_remaining = 0
        self._pomodoro_work_min = 25
        self._pomodoro_break_min = 5
        self._task_list: List[str] = []
        self._last_break_time = time.time()

    def toggle_focus_mode(self) -> None:
        """Hide sidebar noise, enlarge targets, calm colours."""
        self._focus_mode = not self._focus_mode
        sidebar = getattr(self, "sidebar", None)
        if sidebar is not None:
            sidebar.setVisible(not self._focus_mode)
        banner = getattr(self, "banner", None)
        if banner is not None:
            banner.setVisible(not self._focus_mode)
        self._update_banner()
        msg = "Focus mode on: distractions hidden." if self._focus_mode else "Focus mode off."
        self._speak(msg)
        self._announce(msg, cue="done")

    # ------------------------------------------------------------------
    # Pomodoro timer
    # ------------------------------------------------------------------
    def _start_pomodoro(self) -> None:
        if self._pomodoro_timer is not None:
            self._pomodoro_timer.stop()
        self._pomodoro_phase = "work"
        self._pomodoro_remaining = self._pomodoro_work_min * 60
        self._pomodoro_timer = QTimer(self)
        self._pomodoro_timer.timeout.connect(self._pomodoro_tick)
        self._pomodoro_timer.start(1000)
        self._speak(f"Pomodoro started: {self._pomodoro_work_min} minutes of focus.")
        self._update_pomodoro_label()

    def _stop_pomodoro(self) -> None:
        if self._pomodoro_timer is not None:
            self._pomodoro_timer.stop()
            self._pomodoro_timer = None
        self._pomodoro_remaining = 0
        self._update_pomodoro_label()
        self._speak("Pomodoro stopped.")

    def _pomodoro_tick(self) -> None:
        self._pomodoro_remaining -= 1
        if self._pomodoro_remaining <= 0:
            if self._pomodoro_phase == "work":
                self._pomodoro_phase = "break"
                self._pomodoro_remaining = self._pomodoro_break_min * 60
                self._speak(f"Focus time over. Take a {self._pomodoro_break_min}-minute break.")
                self._announce("Break time!", cue="done")
            else:
                self._pomodoro_phase = "work"
                self._pomodoro_remaining = self._pomodoro_work_min * 60
                self._speak("Break over. Back to focus.")
                self._announce("Focus time!", cue="done")
        self._update_pomodoro_label()

    def _update_pomodoro_label(self) -> None:
        label = getattr(self, "pomodoro_label", None)
        if label is None:
            return
        mins, secs = divmod(max(0, self._pomodoro_remaining), 60)
        phase = "Focus" if self._pomodoro_phase == "work" else "Break"
        label.setText(f"{phase}: {mins:02d}:{secs:02d}")

    # ------------------------------------------------------------------
    # Task checklist
    # ------------------------------------------------------------------
    def add_task(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self._task_list.append(text)
        self._refresh_task_list()
        self._speak(f"Task added: {text}")

    def complete_task(self, index: int) -> None:
        if 0 <= index < len(self._task_list):
            done = self._task_list.pop(index)
            self._refresh_task_list()
            self._speak(f"Task done: {done}")
            self._announce(f"Completed: {done}", cue="done")

    def _refresh_task_list(self) -> None:
        widget = getattr(self, "task_list_widget", None)
        if widget is None:
            return
        widget.clear()
        for i, task in enumerate(self._task_list):
            item = QListWidgetItem(f"{i + 1}. {task}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            widget.addItem(item)

    # ------------------------------------------------------------------
    # Break reminder (every N minutes of continuous use)
    # ------------------------------------------------------------------
    def check_break_reminder(self) -> None:
        now = time.time()
        interval = getattr(self, "_break_interval_min", 30) * 60
        if now - self._last_break_time >= interval:
            self._last_break_time = now
            self._speak("You have been using the computer for a while. Consider taking a short break.")
            self._announce("Break reminder", cue="info")
