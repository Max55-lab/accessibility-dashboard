"""System-tray controller for ``general.minimize_to_tray``.

Qt hides the icon entirely on platforms without a system tray (and in offscreen
tests), so the dashboard degrades to a normal window instead of failing.  The
controller never starts any module: it only offers Open / Stop all / Quit.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon


class TrayController:
    """Small wrapper around ``QSystemTrayIcon`` used by ``MainWindow``."""

    def __init__(self, owner: Any, on_open: Callable[[], None], on_stop: Callable[[], None],
                 on_quit: Callable[[], None]) -> None:
        self.owner = owner
        self.icon: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = QSystemTrayIcon(owner)
        icon.setIcon(QIcon())
        icon.setToolTip("Accessibility Dashboard")
        menu = QMenu()
        show = menu.addAction("Open dashboard")
        show.triggered.connect(on_open)
        stop = menu.addAction("Stop all modules")
        stop.triggered.connect(on_stop)
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(on_quit)
        icon.setContextMenu(menu)
        icon.activated.connect(self._on_activated)
        icon.show()
        self.icon = icon

    @staticmethod
    def available() -> bool:
        return bool(QSystemTrayIcon.isSystemTrayAvailable())

    def _on_activated(self, reason: Any) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.owner.showNormal()
            self.owner.raise_()
            self.owner.activateWindow()

    def notify(self, message: str) -> None:
        if self.icon is not None:
            self.icon.showMessage("Accessibility Dashboard", message, QSystemTrayIcon.MessageIcon.Information, 4000)

    def hide(self) -> None:
        if self.icon is not None:
            self.icon.hide()
