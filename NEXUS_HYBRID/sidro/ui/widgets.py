"""Shared widgets, styles and small helpers used by the pages.

The palette and the card language mirror the SIDRO presentation: deep
navy surfaces, one blue accent, soft 1 px borders, generous targets and a clear
typographic hierarchy (eyebrow, title, rule, subtitle).
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sidro.ui.icons import pixmap

CHECK = (Path(__file__).with_name("assets") / "check.png").as_posix()
CHEVRON = (Path(__file__).with_name("assets") / "chevron.png").as_posix()

APP_STYLE = f"""
QMainWindow, QWidget {{ background: #0A0F16; color: #E9F1F8; font-family: 'Segoe UI', Arial; font-size: 11pt; }}
QLabel {{ background: transparent; }}
QWidget#PageContent {{ background: transparent; }}

QFrame#Sidebar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0C1420, stop:1 #0A1018);
                  border-right: 1px solid #1E344B; }}
QLabel#Brand {{ color: #E9F1F8; font-family: 'Bahnschrift', 'Segoe UI', Arial; font-size: 21px; font-weight: 700; }}
QLabel#Sub {{ color: #6B7F93; font-size: 8px; font-weight: 600; }}
QLabel#SideLabel {{ color: #5C7A93; font-size: 8px; font-weight: 700; padding: 2px 4px 6px 4px; }}
QLabel#Logo {{ background: #133049; border: 1px solid #244B67; border-radius: 11px; }}
QLabel#SideHint {{ color: #5C7A93; font-size: 8pt; }}
QFrame#SideCard {{ background: #0D1A27; border: 1px solid #1E344B; border-radius: 12px; }}
QLabel#SideStrong {{ color: #CFE2EF; font-size: 9pt; font-weight: 600; }}
QLabel#Dot {{ color: #4FD1A1; font-size: 10pt; }}

QFrame#PageHeader {{ background: transparent; border: none; }}
QFrame#Rule {{ background: #37A6F0; border: none; border-radius: 2px; }}
QLabel#Eyebrow {{ color: #37A6F0; font-size: 8px; font-weight: 800; }}
QLabel#Heading {{ color: #E9F1F8; font-family: 'Bahnschrift', 'Segoe UI', Arial; font-size: 30px; font-weight: 700; }}
QLabel#Section {{ color: #8FD0FF; font-size: 11px; font-weight: 800; padding-top: 14px; }}
QLabel#Muted {{ color: #9FB3C4; }}
QLabel#Banner {{ background: #0D1A27; border: 1px solid #223A52; border-left: 3px solid #37A6F0;
                 border-radius: 12px; padding: 13px 16px; color: #C9D8E5; font-size: 11pt; }}

QPushButton {{ background: #13202E; color: #E9F1F8; border: 1px solid #2B465C; border-radius: 12px;
               padding: 11px 16px; text-align: center; }}
QPushButton:hover {{ background: #18293A; border-color: #3E6C8C; }}
QPushButton:pressed {{ background: #0F1B26; }}
QPushButton:focus {{ border: 2px solid #9AD6FF; }}
QPushButton#Primary {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2F86C9, stop:1 #37A6F0);
                       border: 1px solid #5FBBF5; color: #FFFFFF; font-weight: 700; }}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3C9AD9, stop:1 #4FB5F7);
                             border-color: #8FD0FF; }}
QPushButton#Danger {{ background: #2A1620; border-color: #5E2D3A; color: #FFD9E0; }}
QPushButton#Danger:hover {{ background: #351B27; border-color: #7E4050; }}
QPushButton#Danger:focus {{ border: 2px solid #FFC2CE; }}
QPushButton#Nav {{ text-align: left; font-size: 11pt; padding: 10px 12px; border-radius: 10px;
                   background: transparent; border: 1px solid transparent; color: #B9CBD9; }}
QPushButton#Nav:hover {{ background: #12202E; border-color: #1E344B; color: #E9F1F8; }}
QPushButton#Nav:checked {{ background: #15344C; border: 1px solid #2F6E96; color: #FFFFFF; font-weight: 600; }}
QPushButton#Nav:focus {{ border: 2px solid #9AD6FF; }}
QPushButton#Phrase {{ min-height: 64px; font-size: 12pt; font-weight: 600; }}
QPushButton#Tile {{ min-height: 132px; padding: 0px; background: #101B29;
                    border: 1px solid #223A52; border-radius: 14px; }}
QPushButton#Tile:hover {{ background: #142438; border-color: #35617F; }}
QPushButton#Tile:focus {{ border: 2px solid #9AD6FF; }}
QPushButton#DangerTile {{ min-height: 132px; padding: 0px; background: #1E141D;
                          border: 1px solid #52303C; border-radius: 14px; }}
QPushButton#DangerTile:hover {{ background: #2A1620; border-color: #7E4050; }}
QPushButton#DangerTile:focus {{ border: 2px solid #FFC2CE; }}
QLabel#TileTitle {{ font-family: 'Bahnschrift', 'Segoe UI', Arial; font-size: 14pt; font-weight: 700; color: #E9F1F8; }}
QLabel#TileDetail {{ font-size: 9.5pt; color: #9FB3C4; }}
QLabel#TileNum {{ color: #5F7E95; font-size: 8pt; font-weight: 700; }}
QLabel#TileIcon {{ background: #133049; border: 1px solid #244B67; border-radius: 10px; }}
QPushButton#DangerTile QLabel#TileTitle {{ color: #FFD9E0; }}
QPushButton#DangerTile QLabel#TileDetail {{ color: #D9A9B4; }}
QPushButton#DangerTile QLabel#TileIcon {{ background: #3A1D28; border-color: #6E3644; }}

QLineEdit, QComboBox, QListWidget, QTextEdit {{ background: #0E1A26; border: 1px solid #2B465C;
              border-radius: 10px; padding: 8px 10px; color: #E9F1F8; selection-background-color: #2F86C9; }}
QLineEdit {{ min-height: 34px; padding: 6px 10px; }}
QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTextEdit:focus {{ border: 2px solid #9AD6FF; }}
QComboBox {{ min-height: 34px; padding-right: 30px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
                        width: 28px; border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url("{CHEVRON}"); width: 12px; height: 8px; }}
QComboBox QAbstractItemView {{ background: #101B29; border: 1px solid #2B465C;
                               selection-background-color: #17405E; color: #E9F1F8;
                               padding: 4px; outline: none; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 4px 8px; }}
QTextEdit {{ font-size: 10.5pt; }}
QListWidget::item {{ padding: 8px; border-radius: 8px; }}
QListWidget::item:hover {{ background: #16283A; }}
QListWidget::item:selected {{ background: #17405E; color: #FFFFFF; }}
QListWidget::item:focus {{ border: 2px solid #9AD6FF; }}

QCheckBox {{ spacing: 10px; padding: 7px 4px; color: #D6E3EE; }}
QCheckBox::indicator {{ width: 20px; height: 20px; border-radius: 6px;
                        border: 1px solid #35526B; background: #0E1A26; }}
QCheckBox::indicator:hover {{ border-color: #4E86AC; background: #12202E; }}
QCheckBox::indicator:checked {{ background: #37A6F0; border-color: #6CC4F7; image: url("{CHECK}"); }}
QCheckBox:focus {{ background: #12202E; border-radius: 8px; }}

QSlider {{ min-height: 30px; }}
QSlider::groove:horizontal {{ height: 6px; background: #16283A; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: #37A6F0; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
                              background: #E9F1F8; border: 2px solid #37A6F0; }}
QSlider::handle:horizontal:hover {{ background: #FFFFFF; border-color: #8FD0FF; }}
QSlider:focus {{ border: 1px solid #9AD6FF; border-radius: 8px; }}

QProgressBar {{ background: #121F29; border: 1px solid #2B465C; border-radius: 8px; text-align: center; }}
QProgressBar::chunk {{ background: #37A6F0; border-radius: 7px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: #27435A; border-radius: 6px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #35607F; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QToolTip {{ background: #101B29; color: #E9F1F8; border: 1px solid #2B465C; padding: 6px; }}

QFrame#AppFooter {{ background: #0A0F16; border-top: 1px solid #16283A; }}
QLabel#Foot {{ color: #5C7A93; font-size: 8pt; }}
QMenu {{ background: #101B29; color: #E9F1F8; border: 1px solid #2B465C; }}
QMenu::item:selected {{ background: #17405E; }}
"""

EYEBROWS = {
    "Start here": "WELCOME",
    "Hands-free input": "INPUT",
    "Apps & windows": "APPS",
    "Web & browsing": "BROWSING",
    "Read aloud": "READING",
    "Display & comfort": "DISPLAY",
    "External tools": "TOOLS",
    "Tutorial & help": "GUIDE",
}


def page(title: str, subtitle: str):
    """A scrolling page with the deck-style header; returns (scroll, body layout)."""
    content = QWidget()
    content.setObjectName("PageContent")
    layout = QVBoxLayout(content)
    layout.setContentsMargins(34, 26, 34, 30)
    layout.setSpacing(12)

    header = QFrame()
    header.setObjectName("PageHeader")
    header_layout = QVBoxLayout(header)
    header_layout.setContentsMargins(0, 4, 0, 0)
    header_layout.setSpacing(7)

    eyebrow = QLabel(EYEBROWS.get(title, "SIDRO"))
    eyebrow.setObjectName("Eyebrow")
    head = QLabel(title)
    head.setObjectName("Heading")
    head.setWordWrap(True)
    head.setProperty("i18n_title", title)  # translated when BCS menu text is on
    rule = QFrame()
    rule.setObjectName("Rule")
    rule.setFixedSize(52, 3)
    note = QLabel(subtitle)
    note.setObjectName("Muted")
    note.setWordWrap(True)
    note.setProperty("i18n_subtitle", subtitle)

    header_layout.addWidget(eyebrow)
    header_layout.addWidget(head)
    header_layout.addWidget(rule)
    header_layout.addWidget(note)
    layout.addWidget(header)
    layout.addSpacing(10)

    scroll = QScrollArea()
    scroll.setAccessibleName(f"{title} page")
    scroll.setProperty("i18n_page_title", title)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(content)
    scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
    return scroll, layout


def section(layout: QVBoxLayout, text: str) -> None:
    label = QLabel(text.upper())
    label.setObjectName("Section")
    layout.addWidget(label)


def hint(layout: QVBoxLayout, text: str) -> None:
    label = QLabel(text)
    label.setObjectName("Muted")
    label.setWordWrap(True)
    layout.addWidget(label)


class TileButton(QPushButton):
    """A big card showing an icon, a title and one line of description.

    Looks like the cards in the presentation but stays one click target and one
    screen-reader stop.
    """

    def __init__(
        self,
        title: str,
        description: str,
        object_name: str = "Tile",
        icon_name: str | None = None,
        index: int | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName(object_name)
        self.setToolTip(description)
        self.setAccessibleName(f"{title}. {description}")
        self.setAccessibleDescription(description)
        self.setMinimumHeight(132)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        box = QVBoxLayout(self)
        box.setContentsMargins(18, 15, 18, 16)
        box.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.setContentsMargins(0, 0, 0, 4)
        if icon_name:
            chip = QLabel()
            chip.setObjectName("TileIcon")
            chip.setFixedSize(38, 38)
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            colour = "#F2A2B0" if object_name == "DangerTile" else "#8FD0FF"
            chip.setPixmap(pixmap(icon_name, colour, 20))
            chip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            top.addWidget(chip)
        top.addStretch(1)
        if index is not None:
            number = QLabel(f"{index:02d}")
            number.setObjectName("TileNum")
            number.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            top.addWidget(number, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(top)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("TileTitle")
        self.detail_label = QLabel(description)
        self.detail_label.setObjectName("TileDetail")
        self.detail_label.setWordWrap(True)
        box.addStretch(1)
        for label in (self.title_label, self.detail_label):
            # let the click fall through to the card itself
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            box.addWidget(label)


def tile(
    title: str,
    description: str,
    handler,
    object_name: str = "Tile",
    icon_name: str | None = None,
    index: int | None = None,
) -> QPushButton:
    btn = TileButton(title, description, object_name, icon_name, index)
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
