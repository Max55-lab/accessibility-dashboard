"""Hands-free input page: dwell click, keyboard, scanning, phrase board, voice, gaze bridge."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QSlider,
)

from nexus_hybrid.core.dwell import DWELL_GESTURES
from nexus_hybrid.core.voice import VOICE_KEYPAD, supported_commands_text
from nexus_hybrid.ui.widgets import action_button, hint, page, section


def build_input_page(win):
    scroll, layout = page(
        "Hands-free input",
        "Built for tremors, limited reach, one hand, or no hand movement at all.",
    )

    section(layout, "1. Click for me (hover to click)")
    win.dwell_btn = action_button("Turn click for me ON", win.toggle_dwell, True, 56)
    layout.addWidget(win.dwell_btn)
    win.dwell_label = QLabel("")
    win.dwell_label.setObjectName("Muted")
    layout.addWidget(win.dwell_label)
    win.dwell_slider = QSlider(Qt.Orientation.Horizontal)
    win.dwell_slider.setMinimum(5)
    win.dwell_slider.setMaximum(40)
    win.dwell_slider.valueChanged.connect(win._on_input_settings_changed)
    layout.addWidget(win.dwell_slider)
    win.jitter_label = QLabel("")
    win.jitter_label.setObjectName("Muted")
    layout.addWidget(win.jitter_label)
    win.jitter_slider = QSlider(Qt.Orientation.Horizontal)
    win.jitter_slider.setMinimum(4)
    win.jitter_slider.setMaximum(60)
    win.jitter_slider.valueChanged.connect(win._on_input_settings_changed)
    layout.addWidget(win.jitter_slider)

    gesture_row = QHBoxLayout()
    gesture_row.addWidget(QLabel("A finished hover should"))
    win.dwell_gesture_combo = QComboBox()
    win.dwell_gesture_combo.addItems(list(DWELL_GESTURES))
    win.dwell_gesture_combo.setAccessibleName("What a finished dwell does")
    win.dwell_gesture_combo.currentTextChanged.connect(win._on_gesture_changed)
    gesture_row.addWidget(win.dwell_gesture_combo)
    gesture_row.addStretch(1)
    layout.addLayout(gesture_row)

    hint(
        layout,
        "A ring fills next to the pointer. Move away to cancel; press F9 or Stop everything to end it. "
        "Small shakes are ignored, so a tremor does not reset the timer. Drag holds the button down on the "
        "first hover and lets go on the next, so you can move something between two hovers.",
    )

    section(layout, "2. On-screen keyboard and navigation keys")
    row = QHBoxLayout()
    row.addWidget(action_button("Open big keyboard", win.open_keyboard, True))
    row.addWidget(action_button("Open navigation keys", win.open_key_bar))
    layout.addLayout(row)
    win.key_size_label = QLabel("")
    win.key_size_label.setObjectName("Muted")
    layout.addWidget(win.key_size_label)
    win.key_size_slider = QSlider(Qt.Orientation.Horizontal)
    win.key_size_slider.setMinimum(16)
    win.key_size_slider.setMaximum(44)
    win.key_size_slider.valueChanged.connect(win._on_input_settings_changed)
    layout.addWidget(win.key_size_slider)
    hint(
        layout,
        "Both windows refuse to take focus, so the keys go to the app you were using. "
        "The navigation bar sends Tab, Shift+Tab, Enter, Space, Escape and the arrow keys.",
    )

    section(layout, "3. One-key scanning")
    win.scan_btn = action_button("Start one-key scanning", win.start_scanning, True)
    layout.addWidget(win.scan_btn)
    win.scan_speed_label = QLabel("")
    win.scan_speed_label.setObjectName("Muted")
    layout.addWidget(win.scan_speed_label)
    win.scan_slider = QSlider(Qt.Orientation.Horizontal)
    win.scan_slider.setMinimum(600)
    win.scan_slider.setMaximum(3000)
    win.scan_slider.setSingleStep(100)
    win.scan_slider.valueChanged.connect(win._on_input_settings_changed)
    layout.addWidget(win.scan_slider)
    col_row = QHBoxLayout()
    col_row.addWidget(QLabel("Tiles per row"))
    win.scan_columns = QComboBox()
    win.scan_columns.addItems(["2", "3", "4"])
    win.scan_columns.currentTextChanged.connect(win._on_input_settings_changed)
    col_row.addWidget(win.scan_columns)
    col_row.addStretch(1)
    layout.addLayout(col_row)
    hint(
        layout,
        "The grid can also walk another app's own buttons - Word's Save, a browser's Back. "
        "Choose 'Scan the app in front': its controls are read first, so Space then presses the "
        "highlighted one through the system's accessibility API, not the mouse. Press Escape in "
        "the grid to go back, and open the program once before scanning so it is the app I remember.",
    )

    section(layout, "4. Phrase board")
    hint(
        layout,
        "Press a phrase to type it into the app you were using - one press, one switch, no spelling. "
        "Add your own below; the same wording also works as a spoken voice phrase.",
    )
    win.phrase_layout = QGridLayout()
    win.phrase_layout.setSpacing(10)
    layout.addLayout(win.phrase_layout)
    add_row = QHBoxLayout()
    win.phrase_name = QLineEdit()
    win.phrase_name.setPlaceholderText("Your phrase, e.g. I need water")
    win.phrase_text = QLineEdit()
    win.phrase_text.setPlaceholderText("Text to type (empty = the same words)")
    add_row.addWidget(win.phrase_name, 1)
    add_row.addWidget(win.phrase_text, 1)
    add_row.addWidget(action_button("Add phrase", win.add_custom_phrase))
    layout.addLayout(add_row)
    remove_row = QHBoxLayout()
    win.phrase_remove_combo = QComboBox()
    remove_row.addWidget(win.phrase_remove_combo, 1)
    remove_row.addWidget(action_button("Remove that phrase", win.remove_custom_phrase))
    layout.addLayout(remove_row)
    win.phrase_status = QLabel("")
    win.phrase_status.setObjectName("Muted")
    win.phrase_status.setWordWrap(True)
    layout.addWidget(win.phrase_status)

    section(layout, "5. Voice commands")
    voice_row = QHBoxLayout()
    win.voice_btn = action_button("Press and speak", win.start_voice, True)
    win.voice_stop_btn = action_button("Stop listening", win.stop_voice)
    voice_row.addWidget(win.voice_btn)
    voice_row.addWidget(win.voice_stop_btn)
    layout.addLayout(voice_row)
    win.voice_progress = QProgressBar()
    win.voice_progress.setRange(0, 100)
    win.voice_progress.setValue(0)
    layout.addWidget(win.voice_progress)
    win.voice_status = QLabel("")
    win.voice_status.setObjectName("Muted")
    win.voice_status.setWordWrap(True)
    layout.addWidget(win.voice_status)
    win.voice_engine_label = QLabel("")
    win.voice_engine_label.setObjectName("Muted")
    win.voice_engine_label.setWordWrap(True)
    layout.addWidget(win.voice_engine_label)
    hint(
        layout,
        "No microphone, or no speech engine installed? These buttons do the same job. "
        "They also appear as a one-switch grid when you press F10 without an engine: Space picks the "
        "highlighted command, or click one here.",
    )
    win.voice_keypad = QGridLayout()
    win.voice_keypad.setSpacing(8)
    for index, (label, phrase) in enumerate(VOICE_KEYPAD):
        button = action_button(label, lambda _=False, p=phrase: win.run_voice_phrase(p), False, 52)
        win.voice_keypad.addWidget(button, index // 3, index % 3)
    layout.addLayout(win.voice_keypad)
    win.voice_len_label = QLabel("")
    win.voice_len_label.setObjectName("Muted")
    layout.addWidget(win.voice_len_label)
    win.voice_len_slider = QSlider(Qt.Orientation.Horizontal)
    win.voice_len_slider.setMinimum(3)
    win.voice_len_slider.setMaximum(15)
    win.voice_len_slider.valueChanged.connect(win._on_input_settings_changed)
    layout.addWidget(win.voice_len_slider)
    hint(
        layout,
        supported_commands_text()
        + " F10 starts listening, or opens the command keypad when no speech engine is installed, "
        "so one switch is always enough. \"Lock\" has to be pressed or said twice before it runs.",
    )

    section(layout, "6. Eye / head tracker bridge")
    gaze_row = QHBoxLayout()
    win.gaze_btn = action_button("Start gaze bridge", win.toggle_gaze, True)
    gaze_row.addWidget(win.gaze_btn)
    gaze_row.addWidget(QLabel("Port"))
    win.gaze_port_edit = QLineEdit("8777")
    win.gaze_port_edit.setFixedWidth(100)
    gaze_row.addWidget(win.gaze_port_edit)
    gaze_row.addStretch(1)
    layout.addLayout(gaze_row)
    win.gaze_status = QLabel("")
    win.gaze_status.setObjectName("Muted")
    win.gaze_status.setWordWrap(True)
    layout.addWidget(win.gaze_status)
    hint(
        layout,
        "Accept gaze over local TCP as JSON lines: {\"x\": 0.5, \"y\": 0.4} for a screen position "
        "(add \"px\": true for pixels). Pupil Labs, Tobii bridges, head mice or your own script can send it. "
        "Coordinates cover every monitor, not only the main one. "
        "Combine with Click for me to click by looking and waiting.",
    )

    win.chk_hotkeys = QCheckBox(
        "Global keys: F6 read copied text, F7 scanning, F8 keyboard, F9 stop everything, F10 voice"
    )
    win.chk_hotkeys.stateChanged.connect(win._on_hotkeys_toggled)
    layout.addWidget(win.chk_hotkeys)
    layout.addStretch(1)
    return scroll
