"""The application window: builds the shell and wires the pages and mixins together."""

from __future__ import annotations

from typing import Dict, List, Optional

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sidro.core.actions import SafetyGuard
from sidro.core.announcer import Announcer
from sidro.core.apps import InstalledApp
from sidro.core.bcs import menu_label, page_subtitle, sidebar_text
from sidro.core.dwell import DwellEngine
from sidro.core.event_bus import EventBus
from sidro.core.feedback import Feedback
from sidro.core.gaze import GazeServer
from sidro.core.camera_tracker import CameraHeadTracker
from sidro.core.profiles import DEFAULTS, ProfileStore
from sidro.core.snap import TargetSnapper
from sidro.core.reading import Reader
from sidro.core.speech import SpeechOutput
from sidro.core.tools_registry import ToolStatus
from sidro.platforms.base import AccessibleControl, WindowRef
from sidro.platforms.factory import create_adapter
from sidro.ui.a11y import apply_names
from sidro.ui.audio_recorder import AudioRecorder
from sidro.ui.branding import app_icon
from sidro.ui.dwell_hud import DwellHUD
from sidro.ui.icons import icon
from sidro.ui.key_bar import KeyBar
from sidro.ui.keyboard_overlay import BigKeyboard
from sidro.ui.mixins.apps import AppsMixin
from sidro.ui.mixins.cognitive import CognitiveMixin
from sidro.ui.mixins.dwell import DwellMixin
from sidro.ui.mixins.feedback import FeedbackMixin
from sidro.ui.mixins.gaze import GazeMixin
from sidro.ui.mixins.guide import GuideMixin
from sidro.ui.mixins.keyboard import KeyboardMixin
from sidro.ui.mixins.phrases import PhrasesMixin
from sidro.ui.mixins.reading import ReadingMixin
from sidro.ui.mixins.safety import SafetyMixin
from sidro.ui.mixins.scanning import ScanningMixin
from sidro.ui.mixins.settings import SettingsMixin
from sidro.ui.mixins.status import StatusMixin
from sidro.ui.mixins.tools import ToolsMixin
from sidro.ui.mixins.voice import VoiceMixin
from sidro.ui.pages import PAGE_BUILDERS, PAGES
from sidro.ui.pointer_assist import GlobalHotkeys, PointerAssist
from sidro.ui.scan_overlay import ScanOverlay
from sidro.ui.tray import build_tray

NAV_ICONS = {
    "start": "home",
    "input": "keyboard",
    "apps": "grid_view",
    "web": "language",
    "read": "record_voice_over",
    "display": "palette",
    "tools": "build",
    "help": "help",
}


class MainWindow(
    AppsMixin,
    CognitiveMixin,
    DwellMixin,
    FeedbackMixin,
    GazeMixin,
    GuideMixin,
    KeyboardMixin,
    PhrasesMixin,
    ReadingMixin,
    SafetyMixin,
    ScanningMixin,
    SettingsMixin,
    StatusMixin,
    ToolsMixin,
    VoiceMixin,
    QMainWindow,
):
    apps_loaded = pyqtSignal(list)
    voice_done = pyqtSignal(str, str)
    gaze_received = pyqtSignal(float, float, bool)

    def __init__(self, safe_mode: bool = False) -> None:
        super().__init__()
        self.safe_mode = bool(safe_mode)
        self.setWindowTitle("SIDRO - use this computer with less effort")
        self.resize(1200, 880)
        self.setMinimumSize(940, 660)
        self.setWindowIcon(app_icon())

        self.bus = EventBus()
        self.store = ProfileStore()
        if self.safe_mode:
            # Safe mode starts from factory values and never turns anything on by itself.
            self.store.data = dict(DEFAULTS)
            self.store.data["global_shortcuts"] = False
        self.guard = SafetyGuard()
        self.adapter = create_adapter()
        # Snaps the head-tracked pointer onto real controls, so a coarse camera
        # position still clicks the button instead of a pixel beside it.
        self.snapper = TargetSnapper(self.adapter)
        self.qapp = QApplication.instance()
        self.speech = SpeechOutput(int(self.store.data.get("speech_rate", 170)))
        self.self_voice = bool(self.store.data.get("self_voice", True))
        self.announcer = Announcer(self.speech, enabled=self.self_voice)
        self.dwell = DwellEngine(
            seconds=float(self.store.data.get("dwell_seconds", 1.2)),
            jitter_px=float(self.store.data.get("dwell_jitter", 20)),
        )
        self.pointer = PointerAssist(self)
        self.hotkeys = GlobalHotkeys(self)
        self.hud = DwellHUD()
        self.gaze = GazeServer(self.gaze_received.emit, port=int(self.store.data.get("gaze_port", 8777)))
        self.camera_tracker = CameraHeadTracker(self.gaze_received.emit, camera_index=int(self.store.data.get("camera_index", 0)))
        self.feedback = Feedback(bool(self.store.data.get("sound_cues", True)))
        self.reader = Reader()

        self.dwell_on = False
        self._pointer_pos: Optional[tuple[int, int]] = None
        self._clicks = 0
        self._voice_toggle_at = 0.0
        self._really_quit = False
        self.tray = None
        self._dwell_dragging = False
        self._suppress_click_until = 0.0
        self._pending_voice: dict = {}
        self.nav_buttons: Dict[str, QPushButton] = {}
        self.keyboard: Optional[BigKeyboard] = None
        self.key_bar: Optional[KeyBar] = None
        self.scan: Optional[ScanOverlay] = None
        self.command_scan: Optional[ScanOverlay] = None
        self._scan_controls: List[AccessibleControl] = []
        self._scan_window: Optional[WindowRef] = None
        self.front_timer: Optional[QTimer] = None
        self.recorder: Optional[AudioRecorder] = None
        self.apps: List[InstalledApp] = []
        self.windows: List[WindowRef] = []
        self.ocr_windows: List[WindowRef] = []
        self.tool_status: List[ToolStatus] = []

        self.dwell_timer = QTimer(self)
        self.dwell_timer.setInterval(50)
        self.dwell_timer.timeout.connect(self._dwell_tick)

        self._build_ui()
        apply_names(self)  # name every control a screen reader can land on
        self._wire()
        self._init_cognitive_state()
        self._init_front_tracking()  # remember the last app used, for one-key scanning
        self._load_settings()
        self._apply_camera_settings()
        self._refresh_last_action()
        self._install_shortcuts()
        self.install_focus_speaker()
        self.tray = build_tray(self)
        self._refresh_status()
        self._refresh_tools()
        self.refresh_apps()
        # The welcome is spoken after the window exists, so a blind user knows
        # the keys before touching anything. It is not a modal dialog on purpose.
        QTimer.singleShot(900, self.speak_welcome)
        self.bus.publish("app.started", {"platform": self.adapter.platform_name if self.adapter else "none"})

    def _build_ui(self) -> None:
        root = QWidget()
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(272)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 22, 16, 16)
        side.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 0, 0, 0)
        brand_row.setSpacing(11)
        logo = QLabel()
        logo.setObjectName("Logo")
        logo.setFixedSize(38, 38)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(app_icon().pixmap(30, 30))
        brand_box = QVBoxLayout()
        brand_box.setContentsMargins(0, 0, 0, 0)
        brand_box.setSpacing(2)
        brand = QLabel("SIDRO")
        brand.setObjectName("Brand")
        sub = QLabel("ONE APP FOR EASIER COMPUTING")
        sub.setObjectName("Sub")
        sub.setWordWrap(True)
        self.brand_sub = sub
        brand_box.addWidget(brand)
        brand_box.addWidget(sub)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand_box, 1)
        side.addLayout(brand_row)
        side.addSpacing(16)

        nav_label = QLabel("HELPERS")
        nav_label.setObjectName("SideLabel")
        self.side_label = nav_label
        side.addWidget(nav_label)

        self.pages = QStackedWidget()
        for key, label, _build in PAGE_BUILDERS:
            icon_name = NAV_ICONS.get(key, "apps")
            btn = QPushButton(label.replace("&", "&&"))  # a single & is a mnemonic
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.setIcon(icon(icon_name, "#8AA4BA", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setAccessibleName(f"Go to the {label} page")
            btn.clicked.connect(lambda _=False, page=key: self._goto(page))
            side.addWidget(btn)
            self.nav_buttons[key] = btn

        side.addStretch(1)
        card = QFrame()
        card.setObjectName("SideCard")
        card_box = QVBoxLayout(card)
        card_box.setContentsMargins(12, 11, 12, 12)
        card_box.setSpacing(4)
        status_row = QHBoxLayout()
        status_row.setSpacing(7)
        dot = QLabel("●")
        dot.setObjectName("Dot")
        status_row.addWidget(dot)
        card_title = QLabel("THIS COMPUTER")
        card_title.setObjectName("SideLabel")
        status_row.addWidget(card_title, 1)
        card_box.addLayout(status_row)
        self.platform_label = QLabel("Detecting...")
        self.platform_label.setObjectName("SideStrong")
        self.platform_label.setWordWrap(True)
        card_box.addWidget(self.platform_label)
        hint_label = QLabel("F9 stops every helper at once.")
        hint_label.setObjectName("SideHint")
        hint_label.setWordWrap(True)
        card_box.addWidget(hint_label)
        side.addWidget(card)

        self.last_action_label = QLabel("Last action: none yet")
        self.last_action_label.setObjectName("SideHint")
        self.last_action_label.setWordWrap(True)
        side.addWidget(self.last_action_label)
        self.undo_btn = QPushButton("Undo last action")
        self.undo_btn.setAccessibleName("Undo the last action")
        self.undo_btn.clicked.connect(self.undo_last_action)
        self.undo_btn.setEnabled(False)
        side.addWidget(self.undo_btn)

        shell.addWidget(sidebar)

        body = QWidget()
        body_box = QVBoxLayout(body)
        body_box.setContentsMargins(0, 0, 0, 0)
        body_box.setSpacing(0)
        body_box.addWidget(self.pages, 1)

        footer = QFrame()
        footer.setObjectName("AppFooter")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(22, 8, 22, 8)
        foot.setSpacing(14)
        left_foot = QLabel("SIDRO  ·  everything stays on this computer")
        left_foot.setObjectName("Foot")
        foot.addWidget(left_foot, 1)
        right_foot = QLabel("F1 help   ·   F2 read this page   ·   F9 stop everything")
        right_foot.setObjectName("Foot")
        foot.addWidget(right_foot)
        body_box.addWidget(footer)

        shell.addWidget(body, 1)
        self.setCentralWidget(root)

        for _key, _label, build in PAGE_BUILDERS:
            self.pages.addWidget(build(self))
        first = PAGE_BUILDERS[0][0]
        self.nav_buttons[first].setChecked(True)
        self.nav_buttons[first].setIcon(icon(NAV_ICONS.get(first, "apps"), "#8FD0FF", 18))

    def _page_label(self, page: str) -> str:
        english = next((label for key, label, _build in PAGE_BUILDERS if key == page), page)
        return menu_label(english, self._interface_in_bcs())

    def _apply_menu_language(self) -> None:
        """Translate the sidebar and page headings when the separate switch is on."""
        bcs = self._interface_in_bcs()
        for key, button in self.nav_buttons.items():
            label = self._page_label(key)
            button.setText(label.replace("&", "&&"))
            button.setAccessibleName(
                f"Idi na stranicu: {label}" if bcs else f"Go to the {label} page"
            )
        helpers, subtitle = sidebar_text(bcs)
        self.side_label.setText(helpers)
        self.brand_sub.setText(subtitle)
        for widget in self.findChildren(QLabel):
            title = widget.property("i18n_title")
            if title:
                widget.setText(menu_label(str(title), bcs))
            note = widget.property("i18n_subtitle")
            if note:
                widget.setText(page_subtitle(str(note), bcs))
        for area in self.findChildren(QScrollArea):
            title = area.property("i18n_page_title")
            if title:
                label = menu_label(str(title), bcs)
                area.setAccessibleName(f"{label} - stranica" if bcs else f"{label} page")

    def _goto(self, page: str, announce: bool = True) -> None:
        self.pages.setCurrentIndex(PAGES[page])
        for key, button in self.nav_buttons.items():
            active = key == page
            button.setChecked(active)
            button.setIcon(icon(NAV_ICONS.get(key, "apps"), "#8FD0FF" if active else "#8AA4BA", 18))
        current = self.pages.currentWidget()
        if current is not None and hasattr(current, "verticalScrollBar"):
            current.verticalScrollBar().setValue(0)
        if not announce:
            return
        # One short line: the page walkthrough belongs to F2, not to every move.
        label = self._page_label(page)
        self._announce(f"{label} - stranica." if self._interface_in_bcs() else f"{label} page.")

    def _wire(self) -> None:
        self.bus.subscribe("*", self._on_event)
        self.pointer.moved.connect(self._on_pointer_move)
        self.pointer.mouse_clicked.connect(self._on_real_click)
        self.pointer.error.connect(lambda msg: self.bus.publish("pointer.error", {"error": msg}))
        self.hotkeys.triggered.connect(self._on_hotkey)
        self.apps_loaded.connect(self._on_apps_loaded)
        self.voice_done.connect(self._on_voice_done)
        self.gaze_received.connect(self._on_gaze)

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("F1"), self, activated=self.speak_help)
        QShortcut(QKeySequence("F2"), self, activated=self.speak_this_page)
        QShortcut(QKeySequence("F5"), self, activated=self._refresh_status)
        QShortcut(QKeySequence("F10"), self, activated=self.start_voice)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_focus_mode)
        QShortcut(QKeySequence("Ctrl+Shift+K"), self, activated=self.open_keyboard)

    def _on_event(self, topic: str, payload: object) -> None:
        if hasattr(self, "log_view"):
            self.log_view.append(f"[{topic}] {payload if payload is not None else ''}")

    def closeEvent(self, event) -> None:  # noqa: N802
        # Keep the global keys alive if the person asked for a tray icon. A
        # blind user must not lose F6-F10 just because the window was closed.
        if (
            self.tray is not None
            and self.store.data.get("minimize_to_tray", False)
            and not self._really_quit
        ):
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "SIDRO",
                "Still running. The function keys keep working. Right-click the tray icon to quit.",
            )
            return
        self._shutdown()
        super().closeEvent(event)

    def quit_from_tray(self) -> None:
        self._really_quit = True
        self.close()

    def _shutdown(self) -> None:
        self.dwell_timer.stop()
        if self._dwell_dragging:
            self._dwell_dragging = False
            self.pointer.release()
        if self.dwell_on:
            self.pointer.stop()
        self.hotkeys.stop()
        if self.front_timer is not None:
            self.front_timer.stop()
        if self.gaze.running:
            self.gaze.stop()
        if getattr(self, "_camera_status_timer", None) is not None:
            try:
                self._camera_status_timer.stop()
            except Exception:
                pass
            self._camera_status_timer = None
        if self.camera_tracker.running:
            self.camera_tracker.stop()
        if self.recorder is not None:
            try:
                self.recorder.stop()
            except Exception:
                pass
        try:
            self.announcer.cancel()
        except Exception:
            pass
        self.hud.close()
        if self.keyboard is not None:
            self.keyboard.close()
        if self.key_bar is not None:
            self.key_bar.close()
        if self.scan is not None:
            self.scan.close()
        if self.command_scan is not None:
            self.command_scan.close()
        if self.tray is not None:
            self.tray.hide()
