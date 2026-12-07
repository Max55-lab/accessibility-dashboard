"""The application window: builds the shell and wires the pages and mixins together."""

from __future__ import annotations

from typing import Dict, List, Optional

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from nexus_hybrid.core.actions import SafetyGuard
from nexus_hybrid.core.apps import InstalledApp
from nexus_hybrid.core.dwell import DwellEngine
from nexus_hybrid.core.event_bus import EventBus
from nexus_hybrid.core.feedback import Feedback
from nexus_hybrid.core.gaze import GazeServer
from nexus_hybrid.core.profiles import DEFAULTS, ProfileStore
from nexus_hybrid.core.reading import Reader
from nexus_hybrid.core.speech import SpeechOutput
from nexus_hybrid.core.tools_registry import ToolStatus
from nexus_hybrid.platforms.base import AccessibleControl, WindowRef
from nexus_hybrid.platforms.factory import create_adapter
from nexus_hybrid.ui.a11y import apply_names
from nexus_hybrid.ui.branding import app_icon
from nexus_hybrid.ui.dwell_hud import DwellHUD
from nexus_hybrid.ui.key_bar import KeyBar
from nexus_hybrid.ui.keyboard_overlay import BigKeyboard
from nexus_hybrid.ui.mixins.apps import AppsMixin
from nexus_hybrid.ui.mixins.dwell import DwellMixin
from nexus_hybrid.ui.mixins.feedback import FeedbackMixin
from nexus_hybrid.ui.mixins.gaze import GazeMixin
from nexus_hybrid.ui.mixins.keyboard import KeyboardMixin
from nexus_hybrid.ui.mixins.phrases import PhrasesMixin
from nexus_hybrid.ui.mixins.reading import ReadingMixin
from nexus_hybrid.ui.mixins.safety import SafetyMixin
from nexus_hybrid.ui.mixins.scanning import ScanningMixin
from nexus_hybrid.ui.mixins.settings import SettingsMixin
from nexus_hybrid.ui.mixins.status import StatusMixin
from nexus_hybrid.ui.mixins.tools import ToolsMixin
from nexus_hybrid.ui.mixins.voice import VoiceMixin
from nexus_hybrid.ui.pages import PAGE_BUILDERS, PAGES
from nexus_hybrid.ui.pointer_assist import GlobalHotkeys, PointerAssist
from nexus_hybrid.ui.scan_overlay import ScanOverlay


class MainWindow(
    AppsMixin,
    DwellMixin,
    FeedbackMixin,
    GazeMixin,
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
        self.setWindowTitle("NEXUS HYBRID - use this computer with less effort")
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
        self.speech = SpeechOutput(int(self.store.data.get("speech_rate", 170)))
        self.dwell = DwellEngine(
            seconds=float(self.store.data.get("dwell_seconds", 1.2)),
            jitter_px=float(self.store.data.get("dwell_jitter", 20)),
        )
        self.pointer = PointerAssist(self)
        self.hotkeys = GlobalHotkeys(self)
        self.hud = DwellHUD()
        self.gaze = GazeServer(self.gaze_received.emit, port=int(self.store.data.get("gaze_port", 8777)))
        self.feedback = Feedback(bool(self.store.data.get("sound_cues", True)))
        self.reader = Reader()

        self.dwell_on = False
        self._pointer_pos: Optional[tuple[int, int]] = None
        self._clicks = 0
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
        self._init_front_tracking()  # remember the last app used, for one-key scanning
        self._load_settings()
        self._install_shortcuts()
        self._refresh_status()
        self._refresh_tools()
        self.refresh_apps()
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

        brand = QLabel("NEXUS HYBRID")
        brand.setObjectName("Brand")
        sub = QLabel("ONE APP FOR EASIER COMPUTING")
        sub.setObjectName("Sub")
        sub.setWordWrap(True)
        side.addWidget(brand)
        side.addWidget(sub)
        side.addSpacing(10)

        nav_label = QLabel("HELPERS")
        nav_label.setObjectName("SideLabel")
        side.addWidget(nav_label)

        NAV_ICONS = {
            "start": "🏠",
            "input": "⌨️",
            "apps": "🗂️",
            "web": "🌐",
            "read": "🔊",
            "display": "🎨",
            "tools": "🔧",
            "help": "❓",
        }
        self.pages = QStackedWidget()
        for key, label, _build in PAGE_BUILDERS:
            icon = NAV_ICONS.get(key, "")
            shown = (icon + " " + label) if icon else label
            btn = QPushButton(shown.replace("&", "&&"))  # a single & is a mnemonic
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.setAccessibleName(f"Go to the {label} page")
            btn.clicked.connect(lambda _=False, page=key: self._goto(page))
            side.addWidget(btn)
            self.nav_buttons[key] = btn

        side.addStretch(1)
        self.platform_label = QLabel("Detecting...")
        self.platform_label.setObjectName("Muted")
        self.platform_label.setWordWrap(True)
        side.addWidget(self.platform_label)

        shell.addWidget(sidebar)
        shell.addWidget(self.pages, 1)
        self.setCentralWidget(root)

        for _key, _label, build in PAGE_BUILDERS:
            self.pages.addWidget(build(self))
        first = PAGE_BUILDERS[0][0]
        self.nav_buttons[first].setChecked(True)

    def _goto(self, page: str, announce: bool = True) -> None:
        self.pages.setCurrentIndex(PAGES[page])
        for key, button in self.nav_buttons.items():
            button.setChecked(key == page)
        if not announce:
            return
        label = next((name for key, name, _build in PAGE_BUILDERS if key == page), page)
        self._announce(f"{label} page.")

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
        QShortcut(QKeySequence("F5"), self, activated=self._refresh_status)
        QShortcut(QKeySequence("F10"), self, activated=self.start_voice)
        QShortcut(QKeySequence("Ctrl+Shift+K"), self, activated=self.open_keyboard)

    def _on_event(self, topic: str, payload: object) -> None:
        if hasattr(self, "log_view"):
            self.log_view.append(f"[{topic}] {payload if payload is not None else ''}")

    def closeEvent(self, event) -> None:  # noqa: N802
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
        if self.recorder is not None:
            try:
                self.recorder.stop()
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
        super().closeEvent(event)
