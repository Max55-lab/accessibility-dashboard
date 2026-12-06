"""Unified dashboard: sidebar, module panels, live status and error banner."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from core import autostart
from core.module_base import ModuleState
from core.module_manager import ModuleManager

from .accessibility import apply_accessibility, focus_first_control
from .app_panels import AppBridgePanel, AppControlPanel
from .adaptive_panel import AdaptivePanel
from .extended_panels import (
    AssistantPanel, GazeKeyboardPanel, PrivacyPanel, RoutinesPanel, TasksPanel,
)
from .localization import Localizer
from .panels import EyePanel, ReaderPanel, SwitchPanel, VoicePanel
from .system_panels import HealthPanel, HistoryPanel, TrainingPanel
from .theme import DARK_THEME, FOCUS_THEME, HIGH_CONTRAST_THEME


class FocusOverlay(QWidget):
    """Transient border drawn around the focused/highlighted UI element.

    Native backends (UIA/AT-SPI/AX) report a screen rectangle but cannot style
    other applications' widgets directly; this overlay provides the visible
    focus indicator requested for the reader and the switch scanner.
    """

    def __init__(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_at(self, rect: Any) -> None:
        try:
            left, top, width, height = (int(value) for value in rect)
        except (TypeError, ValueError):
            return
        if width <= 0 or height <= 0:
            return
        self.setGeometry(left - 3, top - 3, width + 6, height + 6)
        self.show()
        self.raise_()
        self._timer.start(2500)

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setPen(QPen(QColor("#ffcc66"), 3, Qt.PenStyle.SolidLine))
        painter.drawRect(self.rect().adjusted(2, 2, -2, -2))
        painter.end()


class MainWindow(QMainWindow):
    """Central hub GUI.  Modules are passed in as abstract ``ModuleBase`` objects."""

    def __init__(
        self,
        bus: Any,
        manager: ModuleManager,
        hotkeys: Any,
        config: Dict[str, Any],
        bridge: Any,
        save_callback: Any,
        services: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__()
        self.bus = bus
        self.manager = manager
        self.hotkeys = hotkeys
        self.config = config
        self.bridge = bridge
        self.save_callback = save_callback
        self.services: Dict[str, Any] = dict(services or {})
        self.panels: Dict[str, QWidget] = {}
        self._overview_status: Dict[str, QLabel] = {}
        self._overview_buttons: Dict[str, QPushButton] = {}
        self.overlay = FocusOverlay()
        self.history_panel: Optional[HistoryPanel] = None
        self.health_panel: Optional[HealthPanel] = None
        self.tasks_panel: Optional[TasksPanel] = None
        self.privacy_panel: Optional[PrivacyPanel] = None
        self.assistant_panel: Optional[AssistantPanel] = None
        self.keyboard_panel: Optional[GazeKeyboardPanel] = None
        self.routines_panel: Optional[RoutinesPanel] = None
        self.adaptive_panel: Optional[AdaptivePanel] = None
        # Page changes are announced only after construction; the first
        # setCurrentRow(0) below is layout setup, not a user action.
        self._announce_pages = False
        self._page_shortcuts: list[QShortcut] = []
        # English page names stay stable for announcements/tests even when the
        # visible navigation labels are translated.
        self._page_names: list[str] = []
        self.tray: Any = None
        self._force_quit = False
        app = QApplication.instance()
        self._base_application_font = QFont(app.font()) if app is not None else QFont()
        self._rest_timer = QTimer(self)
        self._rest_timer.setSingleShot(True)
        self._rest_timer.timeout.connect(lambda: self.manager.start_module("eye"))

        self.setWindowTitle("Accessibility Dashboard")
        self.setMinimumSize(1120, 720)
        self._apply_accessibility_settings()
        self._preference_snapshots: Dict[str, Dict[str, Any]] = {}
        self._preference_subscriptions = (
            bus.subscribe("ui.preferences", self._on_ui_preferences),
            bus.subscribe("ui.preferences.rollback", self._on_ui_preferences_rollback),
        )
        self.bridge.event_received.connect(self._on_event)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        # ---- sidebar ----
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(250)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(0, 18, 0, 12)
        title = QLabel("Accessibility\nDashboard")
        title.setObjectName("appTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side_layout.addWidget(title)
        subtitle = QLabel("unified assistive technology hub")
        subtitle.setObjectName("appSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side_layout.addWidget(subtitle)

        self.nav = QListWidget()
        self.nav.setAccessibleName("Page navigation")
        self.nav.setToolTip("Choose a dashboard page; Alt+1…Alt+0 jumps directly")
        self.nav.currentRowChanged.connect(self._show_page)
        side_layout.addWidget(self.nav, 1)
        settings_button = QPushButton("Settings / hotkeys")
        settings_button.clicked.connect(self.open_settings)
        side_layout.addWidget(settings_button)
        layout.addWidget(sidebar)

        # ---- content ----
        content_column = QVBoxLayout()
        self.error_banner = QFrame()
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setVisible(False)
        banner_row = QHBoxLayout(self.error_banner)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        banner_row.addWidget(self.error_label, 1)
        dismiss = QPushButton("Dismiss")
        dismiss.setObjectName("danger")
        dismiss.clicked.connect(lambda: self.error_banner.setVisible(False))
        banner_row.addWidget(dismiss)
        content_column.addWidget(self.error_banner)

        self.caption_label = QLabel("")
        self.caption_label.setObjectName("demoCaption")
        self.caption_label.setWordWrap(True)
        self.caption_label.setVisible(False)
        content_column.addWidget(self.caption_label)

        self.pages = QStackedWidget()
        content_column.addWidget(self.pages, 1)
        layout.addLayout(content_column, 1)

        self._build_pages()
        self.localizer = Localizer(self.config.get("general", {}).get("language", ""))
        self.localizer.apply(self)
        self._install_page_shortcuts()
        # One pass over every page (including hidden ones in the stack) gives
        # screen readers a name for each control and binds form labels.
        apply_accessibility(self)
        for index in range(self.pages.count()):
            page = self.pages.widget(index)
            if page is not None:
                page.setAccessibleName(self.nav.item(index).text())
                page.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")
        self.nav.setCurrentRow(0)
        self._announce_pages = True
        self._refresh_all_status()
        # UserProfiles publishes its list before the window exists; seed the
        # picker now so a shared PC shows the current person on first paint.
        users = self.services.get("user_profiles")
        if users is not None and self.privacy_panel is not None:
            self.privacy_panel.set_users(users.list_payload())
        faces = self.services.get("face_profiles")
        if faces is not None and self.privacy_panel is not None:
            self.privacy_panel.set_faces(faces.state_payload())
        self._sync_tray()
        if not self.config.get("general", {}).get("onboarding_done", False):
            QTimer.singleShot(400, self._run_onboarding)

    # ------------------------------------------------------------------
    # System tray (general.minimize_to_tray)
    # ------------------------------------------------------------------
    def _sync_tray(self) -> None:
        """Create/remove the tray icon when the setting changes at runtime."""

        enabled = bool(self.config.get("general", {}).get("minimize_to_tray", False))
        if enabled and self.tray is None:
            from .tray import TrayController

            self.tray = TrayController(
                self,
                lambda: (self.showNormal(), self.raise_(), self.activateWindow()),
                self.emergency_stop,
                self.quit_from_tray,
            )
        elif not enabled and self.tray is not None:
            self.tray.hide()
            self.tray = None

    def quit_from_tray(self) -> None:
        """Tray Quit must not be swallowed by the minimize-on-close rule."""

        self._force_quit = True
        self.close()

    # ------------------------------------------------------------------
    def _apply_accessibility_settings(self) -> None:
        """Honour UI scaling and high contrast (the dashboard must be accessible itself)."""

        general = self.config.get("general", {})
        scale = max(80, min(200, int(general.get("ui_scale_percent", 100))))
        app = QApplication.instance()
        if app is not None:
            # Always scale from the original font. Repeated settings saves must
            # not multiply the previous scale (100 -> 125 -> 156 -> ...).
            font = QFont(self._base_application_font)
            if font.pointSize() > 0:
                font.setPointSize(max(8, int(round(font.pointSize() * scale / 100))))
            family = str(general.get("font_family") or "").strip()
            if family:
                font.setFamily(family)
            app.setFont(font)
        stylesheet = DARK_THEME
        if general.get("high_contrast"):
            stylesheet += HIGH_CONTRAST_THEME
        stylesheet += FOCUS_THEME  # must stay last: keyboard focus always visible
        self.setStyleSheet(stylesheet)
        # Honour the reduced-motion preference for Qt's own menu/tooltip
        # animations.  This is also the hook adaptive profiles use.
        reduced = bool(general.get("reduced_motion", False))
        for effect in (
            Qt.UIEffect.UI_AnimateMenu,
            Qt.UIEffect.UI_FadeMenu,
            Qt.UIEffect.UI_AnimateCombo,
            Qt.UIEffect.UI_AnimateTooltip,
            Qt.UIEffect.UI_FadeTooltip,
        ):
            QApplication.setEffectEnabled(effect, not reduced)
        self.setProperty("reducedMotion", reduced)

    def _on_ui_preferences(self, topic: str, payload: Any) -> None:
        """Apply approved adaptive-profile display preferences to the window."""

        if not isinstance(payload, dict):
            return
        settings = payload.get("settings")
        if not isinstance(settings, dict) or not settings:
            return
        general = self.config.setdefault("general", {})
        snapshot = {key: general.get(key) for key in settings}
        rollback_id = str(payload.get("rollback_id") or "")
        if rollback_id:
            self._preference_snapshots[rollback_id] = snapshot
        general.update(settings)
        self._apply_accessibility_settings()
        self.save_callback()
        self._announce("Accessibility profile applied")

    def _on_ui_preferences_rollback(self, topic: str, payload: Any) -> None:
        """Restore the display settings captured before the adaptive apply."""

        rollback_id = str(payload.get("rollback_id") or "") if isinstance(payload, dict) else str(payload or "")
        snapshot = self._preference_snapshots.pop(rollback_id, None)
        if snapshot is None:
            return
        general = self.config.setdefault("general", {})
        for key, value in snapshot.items():
            if value is None:
                general.pop(key, None)
            else:
                general[key] = value
        self._apply_accessibility_settings()
        self.save_callback()
        self._announce("Previous accessibility settings restored")

    def _apply_language(self) -> None:
        """Reload translations and refresh names after a live language change."""

        # Put the previous translation back to English before applying a new
        # one; otherwise switching bs-BA -> en-US would keep translated labels.
        self.localizer.restore(self)
        self.localizer.configure(self.config.get("general", {}).get("language", ""))
        self.localizer.apply(self)
        apply_accessibility(self)
        for index, name in enumerate(self._page_names):
            page = self.pages.widget(index)
            if page is not None:
                page.setAccessibleName(name)

    @staticmethod
    def _exec_modal(dialog: QDialog) -> int:
        """Run a modal dialog and return focus to the control that opened it.

        WCAG 2.1 focus order must survive modal dialogs: after the wizard or
        Settings closes, keyboard users have to land where they left off.  Qt
        does not do this automatically, so the widget is captured before
        ``exec()`` and restored in ``finally`` (also on Cancel / Escape).
        """

        previous = QApplication.focusWidget()
        try:
            return dialog.exec()
        finally:
            try:
                if previous is not None and not dialog.isAncestorOf(previous):
                    previous.setFocus()
            except RuntimeError:  # widget was destroyed while the dialog was open
                pass

    def _run_onboarding(self) -> None:
        from .onboarding import OnboardingDialog

        dialog = OnboardingDialog(self.bus, self)
        dialog.setStyleSheet(self.styleSheet())
        if self._exec_modal(dialog) == QDialog.DialogCode.Accepted:
            self.config.setdefault("general", {})["onboarding_done"] = True
            self.save_callback()

    # ------------------------------------------------------------------
    # Page construction
    # ------------------------------------------------------------------
    def _build_pages(self) -> None:
        self._add_nav_item("Overview")
        self.pages.addWidget(self._build_overview())

        for module in self.manager.all():
            self._add_nav_item(module.display_name)
            if module.module_id == "eye":
                panel: QWidget = EyePanel(module, self)
            elif module.module_id == "voice":
                panel = VoicePanel(module, self)
            elif module.module_id == "reader":
                panel = ReaderPanel(module, self)
            elif module.module_id == "switch":
                panel = SwitchPanel(module, self)
            elif module.module_id == "app_bridge":
                panel = AppBridgePanel(module, self)
            elif module.module_id == "app_control":
                panel = AppControlPanel(module, self)
            else:
                from .module_panel import ModulePanel

                panel = ModulePanel(module, self)
            panel.apply_requested.connect(self._apply_settings)
            panel.start_requested.connect(self.manager.start_module)
            panel.stop_requested.connect(self.manager.stop_module)
            self.pages.addWidget(panel)
            self.panels[module.module_id] = panel

        # System pages are views over shared services, not adapters.  Fallbacks
        # keep the window usable in unit tests that construct it directly.
        from core.action_history import ActionHistory
        from core.metrics import Metrics

        self.services.setdefault("action_history", ActionHistory(self.bus))
        self.services.setdefault("metrics", Metrics(self.bus))
        self._add_nav_item("History & evaluation")
        self.history_panel = HistoryPanel(
            self.bus, self.services["action_history"], self.services["metrics"], self
        )
        self.pages.addWidget(self.history_panel)

        self._add_nav_item("System health")
        self.health_panel = HealthPanel(
            self.bus, self.manager, self.hotkeys, self.config, self.services, self
        )
        self.pages.addWidget(self.health_panel)

        self._add_nav_item("Adaptive profiles")
        self.adaptive_panel = AdaptivePanel(self.bus, self.services, self)
        self.pages.addWidget(self.adaptive_panel)

        self._add_nav_item("Training mode")
        self.pages.addWidget(TrainingPanel(self.bus, self))

        self._add_nav_item("Tasks & evaluation")
        self.tasks_panel = TasksPanel(self.bus, self.services, self)
        self.pages.addWidget(self.tasks_panel)

        self._add_nav_item("Routines")
        self.routines_panel = RoutinesPanel(self.bus, self.services, self)
        self.pages.addWidget(self.routines_panel)

        self._add_nav_item("Privacy & consent")
        self.privacy_panel = PrivacyPanel(self.bus, self.services, self.config, self)
        self.pages.addWidget(self.privacy_panel)

        self._add_nav_item("Assistant & demo")
        self.assistant_panel = AssistantPanel(self.bus, self.services, self)
        self.pages.addWidget(self.assistant_panel)

        self._add_nav_item("Gaze keyboard")
        self.keyboard_panel = GazeKeyboardPanel(self.bus, self.services, self)
        self.pages.addWidget(self.keyboard_panel)

    def _add_nav_item(self, text: str) -> None:
        item = QListWidgetItem(text)
        item.setSizeHint(item.sizeHint() + QSize(0, 8))
        self.nav.addItem(item)
        self._page_names.append(text)

    def _build_overview(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        heading = QLabel("Modules")
        heading.setObjectName("panelTitle")
        root.addWidget(heading)
        hint = QLabel(
            "Enable modules independently and combine them — for example Eye Tracking "
            "for movement and Voice Control for commands."
        )
        hint.setObjectName("panelDescription")
        hint.setWordWrap(True)
        root.addWidget(hint)

        for module in self.manager.all():
            card = QFrame()
            card.setStyleSheet("QFrame { background: #1a212b; border-radius: 10px; }")
            row = QHBoxLayout(card)
            text = QVBoxLayout()
            name = QLabel(module.display_name)
            name.setStyleSheet("font-weight: 700; font-size: 15px;")
            text.addWidget(name)
            desc = QLabel(module.description)
            desc.setObjectName("panelDescription")
            desc.setWordWrap(True)
            text.addWidget(desc)
            row.addLayout(text, 1)
            status = QLabel("Stopped")
            row.addWidget(status)
            button = QPushButton("Start")
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, mid=module.module_id: self.manager.toggle_module(mid)
            )
            row.addWidget(button)
            root.addWidget(card)
            self._overview_status[module.module_id] = status
            self._overview_buttons[module.module_id] = button

        safety_row = QHBoxLayout()
        panic = QPushButton("Stop all modules")
        panic.setObjectName("danger")
        panic.clicked.connect(self.manager.stop_all)
        emergency = QPushButton("EMERGENCY STOP (Alt+Shift+X)")
        emergency.setObjectName("danger")
        emergency.clicked.connect(self.emergency_stop)
        unlock = QPushButton("Unlock input")
        unlock.clicked.connect(self.unlock_input)
        for button in (panic, emergency, unlock):
            safety_row.addWidget(button)
        root.addLayout(safety_row)
        root.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Keyboard navigation of the dashboard itself
    # ------------------------------------------------------------------
    def _install_page_shortcuts(self) -> None:
        """Alt+1…0 select pages 1…10, Alt+Shift+1…0 select 11…20.

        These are window-scoped QShortcuts, not global pynput hotkeys: they
        must not steal keys from the application the user is controlling.
        Ctrl+Tab / Ctrl+Shift+Tab step through the whole stack.
        """

        def bind(sequence: str, target: Any) -> None:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda _checked=False, t=target: t())
            self._page_shortcuts.append(shortcut)

        for modifier in ("Alt", "Alt+Shift"):
            for digit in range(10):
                # Alt+0 is page 10 (and Alt+Shift+0 page 20) by convention.
                index = (digit - 1 if digit else 9) + (10 if "Shift" in modifier else 0)
                bind(f"{modifier}+{digit}", lambda i=index: self._select_page(i))
        bind("Ctrl+Tab", lambda: self._step_page(1))
        bind("Ctrl+Shift+Tab", lambda: self._step_page(-1))

    def _select_page(self, index: int) -> None:
        if 0 <= index < self.nav.count():
            self.nav.setCurrentRow(index)
            QTimer.singleShot(0, self._focus_page_content)

    def _step_page(self, delta: int) -> None:
        count = self.nav.count()
        if count:
            self._select_page((self.nav.currentRow() + delta) % count)

    def _focus_page_content(self) -> None:
        page = self.pages.currentWidget()
        if page is not None:
            focus_first_control(page)

    def _announce(self, text: str, critical: bool = False) -> None:
        """Speak a dashboard event unless focus mode suppresses announcements."""

        helper = self.services.get("help")
        if not critical and helper is not None and getattr(helper, "focus_mode", False):
            return
        self.bus.publish(
            "reader.say",
            {"text": text, "source": "dashboard", "critical": critical},
        )

    # ------------------------------------------------------------------
    # Event routing
    # ------------------------------------------------------------------
    def _show_page(self, row: int) -> None:
        if row >= 0:
            self.pages.setCurrentIndex(row)
            visible = self.nav.item(row).text() if row < self.nav.count() else ""
            name = self._page_names[row] if row < len(self._page_names) else visible
            self.statusBar().showMessage(f"Page: {visible}", 3000)
            if self._announce_pages and name:
                self._announce(f"{name} page")

    def _on_event(self, topic: str, payload: Any) -> None:
        if topic == "system.error":
            source = payload.get("source", "System")
            message = payload.get("message", "")
            self.show_error(source, message)
            self._announce(f"{source}: {message}", critical=True)
        elif topic == "system.warning":
            self.statusBar().showMessage(f"Warning: {payload.get('message', '')}", 6000)
        elif topic == "module.status":
            self._on_module_status(payload)
        elif topic == "hotkey.pressed":
            self._on_hotkey(payload)
        elif topic == "eye.gaze" and "eye" in self.panels:
            self.panels["eye"].set_gaze(payload)
        elif topic == "eye.dwell" and "eye" in self.panels:
            self.panels["eye"].set_dwell(payload)
        elif topic == "eye.calibration" and payload.get("done") and "eye" in self.panels:
            self.panels["eye"].set_calibrated(True)
        elif topic == "voice.transcript" and "voice" in self.panels:
            self.panels["voice"].set_transcript(payload)
        elif topic in ("reader.focus", "reader.hover") and "reader" in self.panels:
            self.panels["reader"].set_focus(payload)
            if payload.get("rect"):
                self.overlay.show_at(payload["rect"])
        elif topic == "speech.status" and "reader" in self.panels:
            self.panels["reader"].set_speech_status(payload)
        elif topic == "switch.highlight" and "switch" in self.panels:
            self.panels["switch"].set_highlight(payload)
            if payload.get("rect"):
                self.overlay.show_at(payload["rect"])
        elif topic == "app.inventory" and "app_bridge" in self.panels:
            self.panels["app_bridge"].set_inventory(payload)
        elif topic == "app.focused" and "app_bridge" in self.panels:
            self.panels["app_bridge"].set_focused(payload)
        elif topic == "ui.tree" and "app_control" in self.panels:
            self.panels["app_control"].set_tree(payload)
        elif topic == "ui.screen" and "app_control" in self.panels:
            self.panels["app_control"].set_screen(payload)
        elif topic == "history.changed" and self.history_panel is not None:
            self.history_panel.refresh()
        elif topic == "safety.confirm":
            self._ask_confirmation(str(payload.get("description", "")))
        elif topic == "safety.state":
            self.statusBar().showMessage(str(payload.get("message", "")), 6000)
        elif topic == "system.idle":
            self.statusBar().showMessage("Idle: heavy input modules may be paused", 5000)
        elif topic == "privacy.state" and self.privacy_panel is not None:
            self.privacy_panel.set_indicator(payload if isinstance(payload, dict) else {})
            indicator = payload.get("indicator", "") if isinstance(payload, dict) else ""
            self.statusBar().showMessage(indicator or "Devices idle", 4000)
        elif topic == "user.list" and self.privacy_panel is not None:
            self.privacy_panel.set_users(payload if isinstance(payload, dict) else {})
        elif topic == "face.state" and self.privacy_panel is not None:
            self.privacy_panel.set_faces(payload if isinstance(payload, dict) else {})
        elif topic == "face.candidate" and isinstance(payload, dict):
            self._confirm_face_switch(payload)
        elif topic == "face.result" and isinstance(payload, dict):
            if payload.get("name"):
                label = "Face candidate" if payload.get("pending") else "Face matched"
                self.statusBar().showMessage(
                    f"{label}: {payload['name']} ({payload.get('score', 0)})", 5000
                )
        elif topic == "privacy.deleted" and self.tasks_panel is not None:
            self.tasks_panel.refresh()
            self.statusBar().showMessage("Local personal data deleted", 6000)
        elif topic == "task.state" and self.tasks_panel is not None:
            recording = bool(payload.get("recording")) if isinstance(payload, dict) else False
            self.tasks_panel.state_label.setText("Recording…" if recording else "Saved")
            if not recording:
                self.tasks_panel.refresh()
        elif topic == "help.suggestions" and self.assistant_panel is not None:
            self.assistant_panel.set_suggestions(payload if isinstance(payload, dict) else {})
        elif topic == "keyboard.text" and self.keyboard_panel is not None:
            self.keyboard_panel.set_state(payload if isinstance(payload, dict) else {})
        elif topic == "keyboard.predictions" and self.keyboard_panel is not None:
            self.keyboard_panel.set_state(payload if isinstance(payload, dict) else {})
        elif topic == "routine.list" and self.routines_panel is not None:
            self.routines_panel.set_routines(payload if isinstance(payload, dict) else {})
        elif topic in ("routine.state", "routine.done") and isinstance(payload, dict):
            if self.routines_panel is not None:
                self.routines_panel.set_state(payload)
            self.statusBar().showMessage(
                f"Routine {payload.get('name', '')}: "
                f"{payload.get('executed', payload.get('steps', '...'))} steps",
                5000,
            )
        elif topic == "simulation.caption" and isinstance(payload, dict):
            self.caption_label.setText(str(payload.get("text", "")))
            self.caption_label.setVisible(bool(payload.get("text")) and not payload.get("done"))
        elif topic == "simulation.recording" and isinstance(payload, dict):
            self.statusBar().showMessage(f"Demo recording: {payload.get('path', '')}", 6000)
        elif topic == "voice.review" and isinstance(payload, dict):
            self.statusBar().showMessage(f"Čuo sam: {payload.get('text', '')} · Ponovi?", 8000)
        elif topic == "eye.recalibration_request":
            self.statusBar().showMessage("Gaze drift detected — use Calibrate to re-calibrate", 8000)
        elif topic == "eye.rest" and isinstance(payload, dict):
            self.manager.stop_module("eye")
            seconds = int(float(payload.get("duration_s", 20)) * 1000)
            self._rest_timer.start(seconds)
            self.statusBar().showMessage(str(payload.get("message", "Rest your eyes")), seconds)
        elif topic in ("safety.blocked", "safety.policy_state") and isinstance(payload, dict):
            self.statusBar().showMessage(f"Safety policy: {payload}", 6000)

    def _on_module_status(self, payload: Dict[str, Any]) -> None:
        module_id = payload.get("module")
        state = payload.get("state", "stopped")
        message = payload.get("message", "")
        status = self._overview_status.get(module_id)
        if status is not None:
            status.setText(state.upper())
            status.setStyleSheet(
                "color: #6ee7a8;" if state == "running" else "color: #ff8f8f;"
            )
        button = self._overview_buttons.get(module_id)
        if button is not None:
            running = state == "running"
            if button.isChecked() != running:
                button.blockSignals(True)
                button.setChecked(running)
                button.blockSignals(False)
            button.setText("Stop" if running else "Start")
        panel = self.panels.get(module_id)
        if panel is not None:
            panel.set_status(state, message)

    def _on_hotkey(self, payload: Dict[str, Any]) -> None:
        action = payload.get("action", "")
        if action.startswith("toggle:"):
            self.manager.toggle_module(action.split(":", 1)[1])
        elif action == "stop_all":
            self.manager.stop_all()
        elif action == "emergency_stop":
            self.emergency_stop()
        elif action == "undo":
            history = self.services.get("action_history")
            if history is not None:
                history.undo()
        elif action == "read_screen":
            self.bus.publish("ui.read_screen", {})
        elif action == "settings":
            self.open_settings()
        elif action == "calibrate" and "eye" in self.panels:
            self.panels["eye"]._request_calibration()
        elif action == "task_record":
            recorder = self.services.get("task_recorder")
            if recorder is not None:
                if recorder.recording:
                    recorder.stop()
                else:
                    recorder.start("task")
        elif action == "help":
            helper = self.services.get("help")
            if helper is not None:
                helper.announce()
        elif action == "demo":
            self.bus.publish("simulation.stop" if self.services.get("simulation") and getattr(self.services["simulation"], "running", False) else "simulation.start", {})
        elif action == "focus_mode":
            helper = self.services.get("help")
            if helper is not None:
                helper.set_focus_mode(not helper.focus_mode)
        elif action == "rest_eyes":
            self.manager.stop_module("eye")
            self._rest_timer.start(20000)
        elif action == "fill_form":
            self.bus.publish("form.fill", {})
        elif action == "profile_save":
            self.bus.publish("context.save", {})
        elif action == "user_next":
            users = self.services.get("user_profiles")
            if users is not None and hasattr(users, "next_name"):
                name = users.next_name()
                if name:
                    self.bus.publish("user.switch", {"name": name})
                else:
                    self.bus.publish(
                        "reader.say", {"text": "Nema sačuvanih korisničkih profila."}
                    )
            else:
                self.statusBar().showMessage("User profiles unavailable", 4000)
        elif action == "speech_cycle":
            from core.external_speech import apply_delegate, next_delegate

            reader_cfg = self.config.setdefault("modules", {}).setdefault("reader", {})
            mode = apply_delegate(
                self.bus,
                self.config,
                next_delegate(reader_cfg.get("speech_delegate", "auto")),
            )
            self.statusBar().showMessage(f"Speech bridge: {mode}", 3000)
            self.bus.publish(
                "reader.say", {"text": f"Govorni most: {mode}." if mode else "Nepoznat režim."}
            )
        elif action == "routine_run":
            # Empty name means "first enabled routine" (RoutineManager handles it).
            self.bus.publish("routine.run", {"name": ""})

    # ------------------------------------------------------------------
    def emergency_stop(self) -> None:
        """Immediately stop modules and lock every further input injection.

        Cancels in-flight automation (routines + simulation) and clears any
        pending confirmation; never disables OS security or other assistive
        technology.
        """

        self.manager.stop_all()
        routines = self.services.get("routines")
        if routines is not None and hasattr(routines, "cancel"):
            routines.cancel()
        simulation = self.services.get("simulation")
        if simulation is not None and hasattr(simulation, "stop"):
            simulation.stop()
        self.bus.publish("routine.stop", {})
        self.bus.publish("simulation.stop", {})
        guard = self.services.get("safety_guard")
        if guard is not None:
            guard.lock(True)  # also clears pending confirmation/retry
        self.bus.publish("safety.cancelled", {})
        self.bus.publish(
            "reader.say", {"text": "Emergency stop. Input is locked.", "critical": True}
        )
        self.show_error("Safety", "EMERGENCY STOP — input injection locked. Use Unlock input to resume.")

    def unlock_input(self) -> None:
        guard = self.services.get("safety_guard")
        if guard is not None:
            guard.lock(False)
        self.statusBar().showMessage("Input unlocked", 3000)

    def _ask_confirmation(self, description: str) -> None:
        answer = QMessageBox.question(
            self,
            "Confirm action",
            f"The following action may change data:\n\n{description}\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        topic = "safety.confirmed" if answer == QMessageBox.StandardButton.Yes else "safety.cancelled"
        self.bus.publish(topic, {"description": description})

    def _confirm_face_switch(self, payload: Dict[str, Any]) -> None:
        """Ask before a startup face guess changes the active person."""

        name = str(payload.get("name", ""))
        label = str(payload.get("label") or name)
        score = payload.get("score", "")
        answer = QMessageBox.question(
            self,
            "Switch profile",
            f"Face matched {label} ({score}). Switch to this profile?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        accepted = answer == QMessageBox.StandardButton.Yes
        self.bus.publish("face.confirm", {"name": name, "accepted": accepted})

    def show_error(self, source: str, message: str) -> None:
        self.error_label.setText(f"<b>{source}:</b> {message}")
        self.error_banner.setVisible(True)
        self.statusBar().showMessage(f"Error in {source}: {message}", 8000)

    def _apply_settings(self, module_id: str, settings: Dict[str, Any]) -> None:
        self.manager.configure_module(module_id, settings)
        self.config.setdefault("modules", {}).setdefault(module_id, {}).update(settings)
        self.save_callback()
        self.statusBar().showMessage(f"{module_id}: settings saved", 3000)

    def _refresh_all_status(self) -> None:
        for module in self.manager.all():
            status = module.status()
            self._on_module_status(
                {"module": module.module_id, "state": status.state.value, "message": status.message}
            )

    def _sync_autostart(self, enabled: bool, previous: Optional[bool] = None) -> None:
        """Write/remove the OS entry only when the user actually changed it."""

        enabled = bool(enabled)
        if previous is not None and bool(previous) == enabled:
            return
        ok, message = autostart.apply(enabled, name=autostart.APP_NAME)
        self.statusBar().showMessage(message, 5000)
        if ok:
            self._announce(message)
        else:
            self.bus.warning("Autostart", message)

    def open_settings(self) -> None:
        from .settings_dialog import SettingsDialog

        def apply_import(imported: Dict[str, Any]) -> None:
            previous_auto_start = bool(
                self.config.get("general", {}).get("auto_start_enabled", False)
            )
            self.config.clear()
            self.config.update(imported)
            self.hotkeys.rebind(self.config.get("hotkeys", {}))
            self._apply_accessibility_settings()
            self._apply_language()
            self._sync_autostart(
                self.config.get("general", {}).get("auto_start_enabled", False),
                previous_auto_start,
            )
            self.save_callback()

        dialog = SettingsDialog(
            self.config.get("hotkeys", {}),
            self.config.get("general", {}),
            self,
            config=self.config,
            on_import=apply_import,
        )
        dialog.setStyleSheet(self.styleSheet())
        if self._exec_modal(dialog) == QDialog.DialogCode.Accepted:
            hotkeys = dialog.values()
            general = dialog.general_values()
            previous_auto_start = bool(
                self.config.get("general", {}).get("auto_start_enabled", False)
            )
            self.config["hotkeys"] = hotkeys
            self.config.setdefault("general", {}).update(general)
            self.hotkeys.rebind(hotkeys)
            safety = self.services.get("safety_guard")
            if safety is not None:
                safety.configure(general)
            executor = self.services.get("action_executor")
            if executor is not None:
                executor.configure(general)
            self._apply_accessibility_settings()
            self._apply_language()
            self._sync_autostart(general.get("auto_start_enabled", False), previous_auto_start)
            self._sync_tray()
            if self.health_panel is not None:
                self.health_panel.refresh()
            self.save_callback()
            self.statusBar().showMessage("Settings saved", 3000)

    def closeEvent(self, event: Any) -> None:
        self.save_callback()
        if self.tray is not None and self.tray.icon is not None and not self._force_quit:
            self.hide()
            event.ignore()
            return
        if self.tray is not None:
            self.tray.hide()
        for unsubscribe in getattr(self, "_preference_subscriptions", ()):
            try:
                unsubscribe()
            except Exception:
                pass
        super().closeEvent(event)
