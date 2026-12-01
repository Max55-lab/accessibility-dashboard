"""Embedded stylesheet (no external asset required at runtime)."""

DARK_THEME = """
QWidget {
    background: #12161c;
    color: #e7edf5;
    font-family: 'Segoe UI', 'Inter', sans-serif;
    font-size: 13px;
}
QMainWindow::separator { background: #232a34; width: 1px; }
QFrame#sidebar { background: #171d25; border-right: 1px solid #2a3441; }
QLabel#appTitle { font-size: 20px; font-weight: 700; color: #7fd1ff; }
QLabel#appSubtitle { color: #93a3b8; font-size: 12px; }
QLabel#panelTitle { font-size: 18px; font-weight: 700; }
QLabel#panelDescription { color: #9fb0c4; }
QLabel#statusOk { color: #6ee7a8; }
QLabel#statusError { color: #ff8f8f; }
QListWidget {
    background: transparent; border: none; padding: 6px;
}
QListWidget::item {
    padding: 12px 14px; border-radius: 8px; margin: 2px 4px;
}
QListWidget::item:selected { background: #23415c; color: #ffffff; }
QListWidget::item:hover { background: #1e2b39; }
QPushButton, QToolButton {
    background: #243044; color: #e7edf5; border: 1px solid #34445c;
    border-radius: 6px; padding: 7px 14px;
}
QPushButton:hover { background: #2d3c54; }
QPushButton:checked, QPushButton:pressed { background: #2f6ea8; border-color: #4a9ae0; }
QPushButton#danger { background: #5a2b34; border-color: #8c4450; }
QCheckBox, QRadioButton { spacing: 8px; }
QSlider::groove:horizontal { height: 6px; background: #2b3543; border-radius: 3px; }
QSlider::handle:horizontal {
    width: 16px; height: 16px; margin: -5px 0; border-radius: 8px;
    background: #61b8ff; border: 1px solid #b8e1ff;
}
QSpinBox, QLineEdit, QComboBox, QPlainTextEdit {
    background: #1d2530; border: 1px solid #34445c; border-radius: 6px;
    padding: 6px; selection-background-color: #2f6ea8;
}
QFormLayout { spacing: 10px; }
QGroupBox {
    border: 1px solid #2a3441; border-radius: 8px; margin-top: 14px;
    font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QFrame#errorBanner {
    background: #4a2630; border: 1px solid #a24c5d; border-radius: 6px;
}
QFrame#previewFrame { background: #0a0d12; border: 1px solid #2a3441; border-radius: 8px; }
QProgressBar { border-radius: 6px; background: #1d2530; height: 12px; }
QProgressBar::chunk { background: #61b8ff; border-radius: 6px; }
QTableWidget { gridline-color: #2a3441; }
QHeaderView::section { background: #1d2530; padding: 6px; }
QToolTip { background: #1d2530; border: 1px solid #34445c; }
"""

# Appended to DARK_THEME when general.high_contrast is enabled in config.json.
# Deliberately uses very high-luminance differences for low-vision users.
HIGH_CONTRAST_THEME = """
QWidget { background: #000000; color: #ffffff; }
QFrame#sidebar { background: #000000; border-right: 2px solid #ffffff; }
QLabel#appTitle, QLabel#panelTitle { color: #ffff00; }
QLabel#panelDescription, QLabel#appSubtitle { color: #ffffff; }
QListWidget::item:selected { background: #ffff00; color: #000000; }
QPushButton { background: #000000; color: #ffffff; border: 2px solid #ffffff; }
QPushButton:hover { background: #ffffff; color: #000000; }
QPushButton#danger { background: #ff0000; color: #ffffff; border: 2px solid #ffffff; }
QSpinBox, QLineEdit, QComboBox, QPlainTextEdit, QTableWidget {
    background: #000000; color: #ffffff; border: 2px solid #ffffff;
}
QHeaderView::section { background: #000000; color: #ffffff; border: 1px solid #ffffff; }
"""

# Always appended last so a visible focus ring survives both themes.  The
# dashboard is used with keyboards and switch devices, so "where am I" must
# never depend on the mouse or on the default (very faint) focus rectangle.
FOCUS_THEME = """
QPushButton:focus, QCheckBox:focus, QRadioButton:focus, QComboBox:focus,
QSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QSlider:focus,
QListWidget:focus, QTableWidget:focus, QTreeWidget:focus {
    border: 2px solid #ffcc66;
}
QListWidget::item:focus { border: 1px solid #ffcc66; }
"""
