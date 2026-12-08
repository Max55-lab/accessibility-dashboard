"""Cognitive support page: focus mode, Pomodoro timer, task checklist, break reminders."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QSpinBox,
    QVBoxLayout,
)

from sidro.ui.widgets import action_button, hint, page, section


def build_cognitive_page(win):
    scroll, layout = page(
        "Cognitive support",
        "Tools for focus, memory and calm computing. ADHD, autism, dyslexia and "
        "other cognitive differences are supported here. Everything is optional.",
    )

    # --- Focus mode ---
    section(layout, "Focus mode")
    hint(
        layout,
        "Hides the sidebar and banner so only the current task is visible. "
        "Large targets and calm colours stay on. Toggle with the button or "
        "press F11.",
    )
    win.focus_btn = action_button("Toggle focus mode", win.toggle_focus_mode, True)
    layout.addWidget(win.focus_btn)

    # --- Pomodoro timer ---
    section(layout, "Pomodoro timer")
    hint(
        layout,
        "Work in short focus blocks with regular breaks. Default: 25 minutes "
        "focus, 5 minutes break. Adjust below.",
    )
    row = QHBoxLayout()
    row.addWidget(QLabel("Focus (min)"))
    win.pomodoro_work_spin = QSpinBox()
    win.pomodoro_work_spin.setRange(1, 90)
    win.pomodoro_work_spin.setValue(25)
    win.pomodoro_work_spin.valueChanged.connect(
        lambda v: setattr(win, "_pomodoro_work_min", v)
    )
    row.addWidget(win.pomodoro_work_spin)
    row.addWidget(QLabel("Break (min)"))
    win.pomodoro_break_spin = QSpinBox()
    win.pomodoro_break_spin.setRange(1, 30)
    win.pomodoro_break_spin.setValue(5)
    win.pomodoro_break_spin.valueChanged.connect(
        lambda v: setattr(win, "_pomodoro_break_min", v)
    )
    row.addWidget(win.pomodoro_break_spin)
    row.addStretch(1)
    layout.addLayout(row)

    win.pomodoro_label = QLabel("Focus: 25:00")
    win.pomodoro_label.setObjectName("Banner")
    win.pomodoro_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(win.pomodoro_label)

    prow = QHBoxLayout()
    prow.addWidget(action_button("Start Pomodoro", win._start_pomodoro, True))
    prow.addWidget(action_button("Stop", win._stop_pomodoro))
    layout.addLayout(prow)

    # --- Task checklist ---
    section(layout, "Task checklist")
    hint(
        layout,
        "Break a big task into small steps. Type each step, then double-click "
        "to check it off. Progress is spoken aloud.",
    )
    task_row = QHBoxLayout()
    win.task_input = QLineEdit()
    win.task_input.setPlaceholderText("Type a step, press Enter…")
    win.task_input.returnPressed.connect(
        lambda: (win.add_task(win.task_input.text()), win.task_input.clear())
    )
    task_row.addWidget(win.task_input, 1)
    task_row.addWidget(action_button("Add", lambda: (win.add_task(win.task_input.text()), win.task_input.clear())))
    layout.addLayout(task_row)

    win.task_list_widget = QListWidget()
    win.task_list_widget.setAccessibleName("Task checklist")
    win.task_list_widget.itemDoubleClicked.connect(
        lambda item: win.complete_task(item.data(Qt.ItemDataRole.UserRole))
    )
    layout.addWidget(win.task_list_widget)
    hint(layout, "Double-click a task to mark it done.")

    # --- Break reminder ---
    section(layout, "Break reminder")
    hint(
        layout,
        "After a set time of continuous use, SIDRO reminds you to take a "
        "short break. Helps prevent fatigue and hyperfocus.",
    )
    brow = QHBoxLayout()
    brow.addWidget(QLabel("Remind every (min)"))
    win.break_interval_spin = QSpinBox()
    win.break_interval_spin.setRange(5, 120)
    win.break_interval_spin.setValue(30)
    win.break_interval_spin.valueChanged.connect(
        lambda v: setattr(win, "_break_interval_min", v)
    )
    brow.addWidget(win.break_interval_spin)
    brow.addStretch(1)
    layout.addLayout(brow)

    # --- Calm mode ---
    section(layout, "Calm mode")
    win.chk_calm = QCheckBox("Extra calm: no animations, muted colours, slow transitions")
    win.chk_calm.toggled.connect(
        lambda v: win.store.data.update({"low_stimulation": v})
    )
    layout.addWidget(win.chk_calm)

    layout.addStretch(1)
    return scroll
