"""Offline tests for arbitration, wake word, tray and native backend fixes.

No camera, microphone, screen reader or system tray is required: every external
edge is replaced by a tiny fake so the suite stays deterministic.
"""

from __future__ import annotations

import json
import os
import sys
import time
import types
import unittest
from typing import Any, Dict, List
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QWidget

from core.action_executor import ActionExecutor
from core.action_history import ActionHistory
from core.event_bus import EventBus
from core.input_arbitrator import InputArbitrator
from core.safety import SafetyGuard
from core.wake_word import WakeWordGate
from main import DEFAULT_CONFIG
from modules.screen_reader.backends import (
    AccessibilityElement,
    MacAXBackend,
    QtFallbackBackend,
    WindowsUIABackend,
)
from modules.voice_control.adapter import VoiceControl
from ui.settings_dialog import SettingsDialog


class WakeWordTests(unittest.TestCase):
    def test_phrase_arms_gate_and_strips_prefix(self) -> None:
        gate = WakeWordGate(["hey dashboard"], 5.0)
        self.assertEqual(gate.feed("klikni", 10.0), "")
        self.assertEqual(gate.status(10.0), "waiting")
        self.assertEqual(gate.feed("Hey, dashboard klikni dugme", 11.0), "klikni dugme")
        self.assertEqual(gate.status(11.0), "armed")
        self.assertEqual(gate.feed("skroluj", 12.0), "skroluj")
        gate.disarm()
        self.assertEqual(gate.feed("skroluj", 12.1), "")

    def test_timeout_and_custom_phrase(self) -> None:
        gate = WakeWordGate(["契 control"], 1.0)
        self.assertEqual(gate.feed("契 control", 0.0), "")
        self.assertEqual(gate.feed("klikni", 0.5), "klikni")
        self.assertEqual(gate.feed("klikni", 2.0), "")

    def test_voice_adapter_adds_wake_phrases_to_vosk_grammar(self) -> None:
        captured: Dict[str, Any] = {}

        class FakeRecognizer:
            def __init__(self, model: Any, rate: float, grammar: str = "") -> None:
                captured["grammar"] = json.loads(grammar) if grammar else []
                captured["rate"] = rate

            def SetWords(self, value: bool) -> None:
                captured["words"] = value

        fake_vosk = types.ModuleType("vosk")
        fake_vosk.KaldiRecognizer = FakeRecognizer  # type: ignore[attr-defined]
        with patch.dict(sys.modules, {"vosk": fake_vosk}):
            adapter = VoiceControl(
                EventBus(),
                {
                    "use_grammar": False,
                    "wake_word": True,
                    "wake_phrases": ["hey dashboard"],
                    "samplerate": 16000,
                },
            )
            adapter._model = object()
            adapter._build_wake_recognizer(adapter.effective_settings())
        self.assertEqual(captured["grammar"], ["hey dashboard"])
        adapter.shutdown()

    def test_strip_removes_wake_prefix_but_keeps_parameter(self) -> None:
        gate = WakeWordGate(["hey dashboard"])
        self.assertEqual(gate.strip("Hey dashboard sačuvaj profil Ana"), "sačuvaj profil Ana")
        gate.arm(10.0)
        self.assertTrue(gate.is_armed(10.0))
        self.assertEqual(gate.strip("sačuvaj profil Ana"), "sačuvaj profil Ana")


class ArbitrationTests(unittest.TestCase):
    def test_cooldown_only_blocks_other_sources(self) -> None:
        bus = EventBus()
        events: List[Any] = []
        bus.subscribe("input.suppressed", lambda topic, payload: events.append(payload))
        arbiter = InputArbitrator(bus, 250)
        self.assertTrue(arbiter.allow("voice", "click", 10.0))
        self.assertFalse(arbiter.allow("eye", "click", 10.1))
        self.assertTrue(arbiter.allow("voice", "click", 10.1))
        self.assertTrue(arbiter.allow("eye", "click", 10.5))
        self.assertEqual(events[0]["previous"], "voice")
        arbiter.configure(0)
        self.assertTrue(arbiter.allow("eye", "click", 10.5))

    def test_executor_reports_suppressed_action(self) -> None:
        bus = EventBus()
        executed: List[Any] = []
        bus.subscribe("action.executed", lambda topic, payload: executed.append(payload))
        executor = ActionExecutor(
            bus, ActionHistory(bus), SafetyGuard(bus, {"confirm_destructive": False}),
            {"dry_run": True, "verify_actions": False, "input_cooldown_ms": 500},
        )
        self.assertTrue(executor.execute("type", module="voice", text="a").ok)
        second = executor.execute("type", module="eye", text="b")
        self.assertFalse(second.ok)
        self.assertIn("arbitration", second.detail)
        self.assertEqual(len(executed), 1)
        executor.shutdown()


class BackendTests(unittest.TestCase):
    def test_qt_highlight_restores_original_stylesheet(self) -> None:
        app = QApplication.instance() or QApplication([])
        widget = QWidget()
        widget.setStyleSheet("QWidget { color: red; }")
        backend = QtFallbackBackend()
        handle = AccessibilityElement("Button", handle=widget, backend=backend.name)
        backend.highlight(handle)
        self.assertIn("#ffcc66", widget.styleSheet())
        backend.clear_highlight()
        self.assertEqual(widget.styleSheet(), "QWidget { color: red; }")
        self.assertEqual(backend._original_styles, {})

    def test_uia_scopes_search_to_focused_window(self) -> None:
        class FakeType:
            ProgrammaticName = "ControlType.Window"

        class FakeCurrent:
            ControlType = FakeType()

        class FakeElement:
            Current = FakeCurrent()

            def FindAll(self, scope: Any, condition: Any) -> Any:
                return FakeCollection()

        class FakeWalker:
            def GetParent(self, element: Any) -> Any:
                return FakeElement() if getattr(element, "root", False) else None

        class FakeCollection:
            Length = 1

            def GetElement(self, index: int) -> Any:
                return FakeElement()

        class FakeClient:
            TreeScope_Descendants = 7

        class FakeUIA:
            RawViewWalker = FakeWalker()

            def __init__(self) -> None:
                self.scope = None

            def GetFocusedElement(self) -> Any:
                return FakeElement()

            def CreateTrueCondition(self) -> Any:
                return object()

            def GetRootElement(self) -> Any:
                return None

        client, uia = FakeClient(), FakeUIA()
        backend = WindowsUIABackend.__new__(WindowsUIABackend)
        backend._client, backend._uia = client, uia
        backend._elements_cache = (0.0, [])

        def fake_wrap(self: Any, element: Any) -> Any:
            return AccessibilityElement("Control", backend="uia")

        with patch.object(WindowsUIABackend, "_wrap", fake_wrap):
            self.assertEqual(len(backend.elements()), 1)
            # Second call is served from the short-lived cache.
            self.assertEqual(len(backend.elements()), 1)

    def test_mac_ax_collects_children_of_focused_app(self) -> None:
        class Node:
            def __init__(self, name: str, children: List[Any] | None = None) -> None:
                self.name = name
                self.children = children or []

        root = Node("app", [Node("button"), Node("field", [Node("text")])])
        store = {id(root): {"title": "App", "children": root.children},
                 id(root.children[0]): {"title": "Button", "children": []},
                 id(root.children[1]): {"title": "Field", "children": root.children[1].children},
                 id(root.children[1].children[0]): {"title": "Text", "children": []}}

        def fake_ax(element: Any, attribute: Any, _: Any) -> tuple[int, Any]:
            values = store.get(id(element), {})
            key = {1: "title", 2: "children", 3: "focused_app"}.get(attribute, "")
            return (0, values.get(key))

        backend = MacAXBackend.__new__(MacAXBackend)
        backend._ax = fake_ax
        backend._system = root
        backend._attrs = {"focused_app": 3, "children": 2, "title": 1, "role": 4, "value": 5, "focused": 6}
        collected = backend._collect(root)
        self.assertEqual([node.name for node in collected], ["app", "button", "field", "text"])


class VerifyAndHistoryTests(unittest.TestCase):
    def test_verify_requires_observable_change(self) -> None:
        element = AccessibilityElement("Focus", value="same")
        bus = EventBus()
        verified: List[Any] = []
        bus.subscribe("action.verified", lambda topic, payload: verified.append(payload))
        executor = ActionExecutor(bus, ActionHistory(bus), SafetyGuard(bus))
        with patch("modules.screen_reader.backends.create_backend", return_value=types.SimpleNamespace(describe_focused=lambda: element)):
            result = executor.verify(before="focus|same")
        self.assertFalse(result.ok)
        self.assertIn("No observable change", result.detail)
        self.assertFalse(verified[0]["ok"])
        executor.shutdown()

    def test_click_records_undo_target(self) -> None:
        bus = EventBus()
        history = ActionHistory(bus)
        executor = ActionExecutor(bus, history, SafetyGuard(bus))
        executor._record("click", "Click", "eye", {"undo_element": object()})
        self.assertTrue(history.recent()[0]["reversible"])
        executor.shutdown()


class GuiSettingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])

    def test_modal_focus_is_restored(self) -> None:
        from ui.main_window import MainWindow

        button = QPushButton("Open settings")
        button.show()
        button.setFocus()
        self.app.processEvents()

        dialog = QDialog()
        with patch.object(dialog, "exec", return_value=QDialog.DialogCode.Rejected):
            result = MainWindow._exec_modal(dialog)
        self.assertEqual(result, QDialog.DialogCode.Rejected)
        self.assertIs(QApplication.focusWidget(), button)
        button.close()

    def test_new_general_settings_are_editable(self) -> None:
        general = dict(DEFAULT_CONFIG["general"])
        general["minimize_to_tray"] = True
        general["input_cooldown_ms"] = 400
        dialog = SettingsDialog(dict(DEFAULT_CONFIG["hotkeys"]), general)
        values = dialog.general_values()
        self.assertTrue(values["minimize_to_tray"])
        self.assertEqual(values["input_cooldown_ms"], 400)
        dialog.close()

    def test_close_event_honours_tray(self) -> None:
        from core.hotkey_manager import HotkeyManager
        from core.module_manager import ModuleManager
        from modules.registry import discover_specs, factories_from_specs
        from ui.event_bridge import QtEventBridge
        from ui.main_window import MainWindow

        config = json.loads(json.dumps(DEFAULT_CONFIG))
        config["general"]["minimize_to_tray"] = True
        ModuleManager.config_for = staticmethod(
            lambda module_id: config["modules"].setdefault(module_id, {})
        )
        bus = EventBus()
        manager = ModuleManager(bus, factories_from_specs(discover_specs()))
        bridge = QtEventBridge(bus)
        window = MainWindow(
            bus, manager, HotkeyManager(bus, config["hotkeys"]), config, bridge,
            lambda: None, {},
        )
        window.tray = types.SimpleNamespace(icon=object(), hide=lambda: None)
        event = QCloseEvent()
        window.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertTrue(window.isHidden())
        window.quit_from_tray()
        event = QCloseEvent()
        window.closeEvent(event)
        self.assertTrue(event.isAccepted())
        window.close()
        bridge.close()
        manager.shutdown()
        bus.clear()


if __name__ == "__main__":
    unittest.main()
