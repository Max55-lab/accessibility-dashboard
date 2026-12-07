"""Shared widgets, styles and small helpers used by the pages."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

APP_STYLE = """
QMainWindow, QWidget { background: #0b1117; color: #eaf2f9; font-family: 'Segoe UI', Arial; font-size: 12pt; }
QLabel { background: transparent; }
QFrame#Sidebar { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0a1620, stop:1 #0c1a24);
                 border-right: 1px solid #1d3345; }
QLabel#Brand { color: #8fd0ff; font-size: 20px; font-weight: 800; letter-spacing: 1px; }
QLabel#Sub { color: #7f97ab; font-size: 9px; letter-spacing: 2px; }
QLabel#SideLabel { color: #5f7c92; font-size: 9px; letter-spacing: 2px; font-weight: 700; padding-top: 4px; }
QFrame#PageHeader { background: #101c26; border: 1px solid #21384b; border-radius: 16px; }
QLabel#Heading { color: #ffffff; font-size: 28px; font-weight: 700; }
QLabel#Section { color: #9ddcff; font-size: 14px; font-weight: 700; padding-top: 16px; }
QLabel#Muted { color: #9fb3c4; }
QLabel#Banner { background: #0f1d28; border: 1px solid #2b465c; border-radius: 12px;
                padding: 16px; font-size: 13px; }
QPushButton { background: #16242f; color: #eef5fb; border: 1px solid #2b465c; border-radius: 12px;
              padding: 11px 15px; text-align: left; }
QPushButton:hover { background: #1d3241; border-color: #5ea9e0; }
QPushButton:pressed { background: #12222e; }
QPushButton:focus { border: 3px solid #9ad6ff; }
QPushButton#Nav:focus { border: 3px solid #9ad6ff; background: #17405e; }
QPushButton#Tile:focus { border: 3px solid #9ad6ff; }
QPushButton#Primary:focus { border: 3px solid #bde3ff; }
QPushButton#Danger:focus { border: 3px solid #ffc2ce; }
QPushButton#Phrase:focus { border: 3px solid #9ad6ff; }
QPushButton#Tile { min-height: 96px; padding: 0px; background: #15242f; }
QPushButton#Tile:hover { background: #1c3140; }
QLabel#TileTitle { font-size: 15pt; font-weight: 700; color: #eef5fb; }
QLabel#TileDetail { font-size: 9.5pt; color: #9fb3c4; }
QPushButton#Danger QLabel#TileTitle { color: #ffd9e0; }
QPushButton#Primary { background: #15558a; border-color: #348bd0; font-weight: 700; }
QPushButton#Primary:hover { background: #1a679f; }
QPushButton#Danger { background: #5f1f2b; border-color: #b05264; }
QPushButton#Nav { text-align: left; font-size: 12pt; padding: 14px 16px; border-radius: 10px;
                  border: 1px solid transparent; background: transparent; }
QPushButton#Nav:hover { background: #16283a; border-color: #27435a; }
QPushButton#Nav:checked { background: #17405e; border-color: #3d84b8; color: #ffffff; font-weight: 700; }
QPushButton#Phrase { min-height: 64px; font-size: 12.5pt; font-weight: 600; text-align: center; }
QLineEdit, QComboBox, QListWidget, QTextEdit { background: #121f29; border: 1px solid #2b465c;
              border-radius: 10px; padding: 8px; color: #f1f6fb; }
QLineEdit { min-height: 34px; padding: 6px 10px; }
QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTextEdit:focus { border: 2px solid #9ad6ff; }
QCheckBox:focus { border: 2px solid #9ad6ff; border-radius: 8px; background: #16283a; }
QSlider:focus { border: 2px solid #9ad6ff; border-radius: 8px; background: #16283a; }
QTextEdit { font-size: 10.5pt; }
QListWidget::item { padding: 8px; border-radius: 8px; }
QListWidget::item:hover { background: #16283a; }
QListWidget::item:selected { background: #17405e; color: #ffffff; }
QCheckBox { spacing: 10px; padding: 6px; }
QProgressBar { background: #121f29; border: 1px solid #2b465c; border-radius: 8px; text-align: center; }
QProgressBar::chunk { background: #2f86c9; border-radius: 7px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 4px; }
QScrollBar::handle:vertical { background: #27435a; border-radius: 6px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #35607f; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #101c26; color: #eaf2f9; border: 1px solid #2b465c; padding: 6px; }
"""


def page(title: str, subtitle: str):
    """A scrolling page with a header card; returns (scroll, layout for the body)."""
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(32, 24, 32, 28)
    layout.setSpacing(12)

    header = QFrame()
    header.setObjectName("PageHeader")
    header_layout = QVBoxLayout(header)
    header_layout.setContentsMargins(24, 18, 24, 18)
    header_layout.setSpacing(4)
    head = QLabel(title)
    head.setObjectName("Heading")
    head.setWordWrap(True)
    note = QLabel(subtitle)
    note.setObjectName("Muted")
    note.setWordWrap(True)
    header_layout.addWidget(head)
    header_layout.addWidget(note)
    layout.addWidget(header)
    layout.addSpacing(4)

    scroll = QScrollArea()
    scroll.setAccessibleName(f"{title} page")
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(content)
    scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
    return scroll, layout


def section(layout: QVBoxLayout, text: str) -> None:
    label = QLabel(text)
    label.setObjectName("Section")
    layout.addWidget(label)


def hint(layout: QVBoxLayout, text: str) -> None:
    label = QLabel(text)
    label.setObjectName("Muted")
    label.setWordWrap(True)
    layout.addWidget(label)


class TileButton(QPushButton):
    """A big tile showing its title and one line of description; still one click target."""

    def __init__(self, title: str, description: str, object_name: str = "Tile") -> None:
        super().__init__()
        self.setObjectName(object_name)
        self.setToolTip(description)
        self.setAccessibleName(f"{title}. {description}")
        self.setAccessibleDescription(description)
        self.setMinimumHeight(92)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        box = QVBoxLayout(self)
        box.setContentsMargins(16, 12, 16, 12)
        box.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("TileTitle")
        self.detail_label = QLabel(description)
        self.detail_label.setObjectName("TileDetail")
        self.detail_label.setWordWrap(True)
        for label in (self.title_label, self.detail_label):
            # let the click fall through to the button itself
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            box.addWidget(label)


def tile(title: str, description: str, handler, object_name: str = "Tile") -> QPushButton:
    btn = TileButton(title, description, object_name)
    btn.clicked.connect(lambda _=False: handler())
    return btn


def action_button(text: str, handler, primary: bool = False, height: int = 48) -> QPushButton:
    # "&" is a mnemonic in button text, so "Tutorial & help" would lose it on screen.
    btn = QPushButton(text.replace("&", "&&"))
    if primary:
        btn.setObjectName("Primary")
    btn.setAccessibleName(text)
    btn.setMinimumHeight(height + 4)
    btn.clicked.connect(lambda _=False: handler())
    return btn


def restyle(button: QPushButton) -> None:
    """Re-apply the stylesheet after an object name change (Primary / Danger)."""
    button.style().unpolish(button)
    button.style().polish(button)
