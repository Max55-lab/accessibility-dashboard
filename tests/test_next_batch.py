"""Offline tests for runtime localization, opt-in autostart and critical speech."""

from __future__ import annotations

import json
import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core import autostart
from core.event_bus import EventBus
from core.external_speech import NVDABackend, SilentBackend, SpeechBridge
from core.hotkey_manager import HotkeyManager
from core.module_manager import ModuleManager
from main import DEFAULT_CONFIG
from modules.registry import factories_from_specs, discover_specs
from modules.screen_reader.adapter import ScreenReader
from modules.screen_reader.tts import SpeechEngine
from ui.event_bridge import QtEventBridge
from ui.localization import Localizer
from ui.main_window import MainWindow
from ui.settings_dialog import SettingsDialog

ROOT = Path(__file__).resolve().parents[1]


class FakeLocalEngine:
    """Minimal pyttsx3 stand-in used by the critical-speech tests."""

    def __init__(self) -> None:
        self.calls: List[str] = []
        self.properties: Dict[str, Any] = {}

    def setProperty(self, key: str, value: Any) -> None:
        self.properties[key] = value

    def say(self, text: str) -> None:
        self.calls.append(text)

    def runAndWait(self) -> None:
        return None

    def stop(self) -> None:
        return None


class CriticalExternal:
    """Bridge-like fake that records whether the critical flag arrived."""

    supports_critical = True

    def __init__(self, handled: bool) -> None:
        self.handled = handled
        self.calls: List[tuple] = []

    def speak(self, text: str, critical: bool = False) -> bool:
        self.calls.append((text, critical))
        return self.handled

    def cancel(self) -> None:
        return None


class LocalizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])

    def test_loads_ts_source_without_lrelease(self) -> None:
        localizer = Localizer("bs_BA")
        self.assertTrue(localizer.active)
        self.assertEqual(localizer.language, "bs-BA")
        self.assertEqual(localizer.tr("Overview"), "Pregled")
        self.assertEqual(localizer.tr("Unknown source"), "Unknown source")
        self.assertEqual(Localizer.normalize("en-US"), "")
        self.assertIn("bs-BA", Localizer.available_languages())

    def test_unknown_language_leaves_widgets_untouched(self) -> None:
        root = QWidget()
        label = QLabel("Overview", root)
        Localizer("de-DE").apply(root)
        self.assertEqual(label.text(), "Overview")
        root.close()

    def test_apply_translates_visible_text_and_keeps_state(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        label = QLabel("Overview")
        label.setAccessibleName("Overview")  # previously derived from the label
        button = QPushButton("Emergency stop")
        combo = QComboBox()
        combo.addItems(["Overview", "Eye Tracking"])
        combo.setCurrentIndex(1)
        layout.addWidget(label)
        layout.addWidget(button)
        layout.addWidget(combo)

        localizer = Localizer("bs-BA")
        changed = localizer.apply(root)

        self.assertGreaterEqual(changed, 3)
        self.assertEqual(label.text(), "Pregled")
        self.assertEqual(label.accessibleName(), "Pregled")
        self.assertEqual(button.text(), "Hitno zaustavljanje")
        self.assertEqual(combo.itemText(1), "Praćenje očiju")
        self.assertEqual(combo.currentIndex(), 1)  # selection survives translation

        localizer.restore(root)
        self.assertEqual(label.text(), "Overview")
        self.assertEqual(button.text(), "Emergency stop")
        self.assertEqual(combo.itemText(1), "Eye Tracking")
        self.assertEqual(combo.currentIndex(), 1)
        root.close()

    def test_settings_dialog_changes_language_immediately(self) -> None:
        dialog = SettingsDialog(DEFAULT_CONFIG["hotkeys"], DEFAULT_CONFIG["general"])
        self.assertEqual(dialog.windowTitle(), "Postavke kontrolne ploče")
        dialog.language.setCurrentText("en-US")
        self.assertEqual(dialog.windowTitle(), "Dashboard Settings")
        self.assertEqual(dialog.language.currentText(), "en-US")
        dialog.close()

    def test_config_and_defaults_keep_new_keys_in_sync(self) -> None:
        saved = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["general"], DEFAULT_CONFIG["general"])
        self.assertEqual(saved["modules"]["reader"], DEFAULT_CONFIG["modules"]["reader"])
        self.assertFalse(saved["general"]["auto_start_enabled"])
        self.assertTrue(saved["general"]["start_modules_on_launch"])
        self.assertTrue(saved["modules"]["reader"]["critical_local_fallback"])


class WindowLanguageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])
        self.bus = EventBus()
        self.config = json.loads(json.dumps(DEFAULT_CONFIG))
        ModuleManager.config_for = staticmethod(
            lambda module_id: self.config["modules"].setdefault(module_id, {})
        )
        self.manager = ModuleManager(self.bus, factories_from_specs(discover_specs()))
        self.hotkeys = HotkeyManager(self.bus, self.config["hotkeys"])
        self.bridge = QtEventBridge(self.bus)
        self.window = MainWindow(
            self.bus, self.manager, self.hotkeys, self.config, self.bridge, lambda: None, {}
        )

    def tearDown(self) -> None:
        self.bridge.close()
        self.hotkeys.stop()
        self.manager.shutdown()
        self.window.close()
        self.bus.clear()

    def test_live_language_change_updates_labels_but_keeps_stable_names(self) -> None:
        self.assertEqual(self.window.nav.item(0).text(), "Pregled")
        self.assertEqual(self.window._page_names[0], "Overview")
        self.assertEqual(self.window.nav.accessibleName(), "Page navigation")

        self.config["general"]["language"] = "en-US"
        self.window._apply_language()

        self.assertEqual(self.window.nav.item(0).text(), "Overview")
        self.assertEqual(self.window.nav.accessibleName(), "Page navigation")
        self.assertEqual(self.window._page_names[0], "Overview")

    def test_autostart_entry_is_written_only_when_setting_changes(self) -> None:
        import ui.main_window as main_window_module

        calls: List[tuple] = []
        original = main_window_module.autostart.apply

        def fake_apply(enabled: bool, **kwargs: Any) -> tuple:
            calls.append((enabled, kwargs))
            return True, "fake status"

        main_window_module.autostart.apply = fake_apply  # type: ignore[assignment]
        try:
            self.window._sync_autostart(True, False)
            self.window._sync_autostart(True, True)  # unchanged: no OS write
        finally:
            main_window_module.autostart.apply = original  # type: ignore[assignment]

        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][0])


class AutostartTests(unittest.TestCase):
    def test_xdg_entry_created_and_removed_explicitly(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            ok, _message = autostart.apply(True, platform_name="linux", home=home)
            self.assertTrue(ok)
            path = autostart._xdg_path(home, autostart.APP_NAME)
            self.assertTrue(path.is_file())
            self.assertIn("X-GNOME-Autostart-enabled=true", path.read_text(encoding="utf-8"))
            self.assertTrue(
                autostart.is_enabled(platform_name="linux", home=home)
            )

            ok, _message = autostart.apply(False, platform_name="linux", home=home)
            self.assertTrue(ok)
            self.assertFalse(path.exists())
            self.assertFalse(autostart.is_enabled(platform_name="linux", home=home))

    def test_launchd_entry_uses_program_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            ok, message = autostart.apply(True, platform_name="darwin", home=home)
            self.assertTrue(ok)
            self.assertIn("sljedeće prijave", message)
            path = autostart._launchd_path(home, autostart.APP_NAME)
            payload = plistlib.loads(path.read_bytes())
            self.assertTrue(payload["RunAtLoad"])
            self.assertTrue(payload["ProgramArguments"][1].endswith("main.py"))

    def test_windows_run_key_uses_fake_registry(self) -> None:
        class FakeKey:
            def __init__(self, store: Dict[str, str]) -> None:
                self.store = store

            def __enter__(self) -> "FakeKey":
                return self

            def __exit__(self, *args: Any) -> bool:
                return False

            def SetValueEx(self, name: str, _type: int, _reserved: int, value: str) -> None:
                self.store[name] = value

            def DeleteValue(self, name: str) -> None:
                del self.store[name]

            def QueryValueEx(self, name: str) -> tuple:
                if name not in self.store:
                    raise FileNotFoundError(name)
                return self.store[name], 1

        class FakeRegistry:
            HKEY_CURRENT_USER = "HKCU"
            REG_SZ = 1
            KEY_READ = 1

            def __init__(self) -> None:
                self.store: Dict[str, str] = {}

            def CreateKey(self, _root: str, _subkey: str) -> FakeKey:
                return FakeKey(self.store)

            def OpenKey(self, _root: str, _subkey: str, _reserved: int, _access: int) -> FakeKey:
                return FakeKey(self.store)

            def SetValueEx(
                self, _key: FakeKey, name: str, _type: int, _reserved: int, value: str
            ) -> None:
                self.store[name] = value

            def DeleteValue(self, _key: FakeKey, name: str) -> None:
                del self.store[name]

            def QueryValueEx(self, _key: FakeKey, name: str) -> tuple:
                if name not in self.store:
                    raise FileNotFoundError(name)
                return self.store[name], 1

        registry = FakeRegistry()
        ok, _message = autostart.apply(
            True, platform_name="win32", registry=registry
        )
        self.assertTrue(ok)
        self.assertIn(autostart.APP_NAME, registry.store)
        self.assertTrue(
            autostart.is_enabled(platform_name="win32", registry=registry)
        )

        ok, _message = autostart.apply(False, platform_name="win32", registry=registry)
        self.assertTrue(ok)
        self.assertNotIn(autostart.APP_NAME, registry.store)
        self.assertFalse(autostart.is_enabled(platform_name="win32", registry=registry))

    def test_unsupported_platform_reports_failure(self) -> None:
        ok, message = autostart.apply(True, platform_name="freebsd")
        self.assertFalse(ok)
        self.assertIn("nije podržan", message)


class CriticalSpeechTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bus = EventBus()
        self.fallbacks: List[Dict[str, Any]] = []
        self.delegated: List[Dict[str, Any]] = []
        self.bus.subscribe(
            "speech.critical_fallback",
            lambda topic, payload: self.fallbacks.append(payload),  # type: ignore[arg-type]
        )
        self.bus.subscribe(
            "speech.delegated",
            lambda topic, payload: self.delegated.append(payload),  # type: ignore[arg-type]
        )

    def test_jaws_critical_message_returns_to_local_voice(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "jaws", "critical_local_fallback": True})
        bridge._active = SilentBackend("jaws")

        self.assertFalse(bridge.speak("Hitno zaustavljanje", critical=True))
        self.assertEqual(self.fallbacks[-1]["backend"], "jaws")
        self.assertEqual(self.delegated, [])

        # Ordinary announcements stay with the external reader (no second voice).
        self.assertTrue(bridge.speak("Pregled", critical=False))
        self.assertEqual(self.delegated[-1]["backend"], "jaws")

    def test_voiceover_uses_local_voice_only_when_enabled(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "voiceover", "critical_local_fallback": False})
        bridge._active = SilentBackend("voiceover")
        self.assertTrue(bridge.speak("Greška", critical=True))
        self.assertEqual(self.fallbacks, [])

    def test_nvda_never_gets_a_duplicate_local_voice(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "nvda"})
        backend = NVDABackend()
        backend._test = lambda: 0
        backend._speak = lambda text: 0
        bridge._active = backend

        self.assertTrue(bridge.speak("Hitno", critical=True))
        self.assertEqual(self.fallbacks, [])
        self.assertEqual(self.delegated[-1]["backend"], "nvda")

    def test_speech_engine_passes_critical_flag_and_speaks_locally(self) -> None:
        external = CriticalExternal(handled=False)
        engine = SpeechEngine(self.bus, external=external)
        local = FakeLocalEngine()
        engine._engine = local
        engine.available = True

        engine.say("Hitno", critical=True)

        self.assertEqual(external.calls, [("Hitno", True)])
        self.assertEqual(local.calls, ["Hitno"])

    def test_critical_flag_reaches_reader_from_bus(self) -> None:
        reader = ScreenReader(self.bus)

        class Recorder:
            def __init__(self) -> None:
                self.calls: List[tuple] = []

            def say(self, text: str, interrupt: bool = True, critical: bool = False) -> None:
                self.calls.append((text, critical))

        recorder = Recorder()
        reader.speech = recorder  # type: ignore[assignment]
        reader._on_say_request("reader.say", {"text": "Hitno", "critical": True})
        self.assertEqual(recorder.calls, [("Hitno", True)])
        self.bus.clear()


if __name__ == "__main__":
    unittest.main()
