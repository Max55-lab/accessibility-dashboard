"""Notification-area icon so the global keys survive a closed window.

The menu is the same few things a blind or switch user needs without hunting
for the window: open it, read the clipboard, stop everything, quit.
"""

from __future__ import annotations

from typing import Optional

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from sidro.ui.branding import app_icon


def build_tray(win) -> Optional[QSystemTrayIcon]:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None
    tray = QSystemTrayIcon(app_icon(), win)
    tray.setToolTip("SIDRO - use this computer with less effort")

    menu = QMenu(win)
    open_action = QAction("Open SIDRO", win)
    open_action.triggered.connect(lambda: _show(win))
    read_action = QAction("Read what I copied (F6)", win)
    read_action.triggered.connect(win.read_clipboard)
    stop_action = QAction("Stop everything (F9)", win)
    stop_action.triggered.connect(win.stop_everything)
    quit_action = QAction("Quit SIDRO", win)
    quit_action.triggered.connect(win.quit_from_tray)
    for action in (open_action, read_action, stop_action, quit_action):
        menu.addAction(action)
        action.setEnabled(True)
    menu.addSeparator()
    tray.setContextMenu(menu)

    def activated(reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            _show(win)

    tray.activated.connect(activated)
    tray.show()
    return tray


def _show(win) -> None:
    win.showNormal()
    win.raise_()
    win.activateWindow()
    win._announce("SIDRO window.")
