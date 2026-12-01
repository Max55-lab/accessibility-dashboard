"""Offline tests for voice/hotkey control of profiles and the speech bridge."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.event_bus import EventBus
from core.external_speech import apply_delegate, next_delegate, normalize_delegate
from core.hotkey_manager import HotkeyManager
from core.module_manager import ModuleManager
from core.user_profiles import UserProfiles
from main import DEFAULT_CONFIG
from modules.registry import discover_specs, factories_from_specs
from modules.voice_control.commands import BUILTIN_COMMANDS, CommandRegistry, default_actions
from ui.event_bridge import QtEventBridge
from ui.main_window import MainWindow


class VoiceCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bus = EventBus()
        self.registry = CommandRegistry(BUILTIN_COMMANDS)
        self.actions = default_actions(self.bus)
        self.published: Dict[str, List[Any]] = {}
        for topic in (
            "user.switch",
            "user.save",
            "user.delete",
            "speech.delegate",
            "speech.status.request",
            "focus",
        ):
            self.published[topic] = []
            self.bus.subscribe(
                topic,
                lambda t, payload, bucket=self.published[topic]: bucket.append(payload),
            )

    def _match(self, text: str) -> Any:
        found = self.registry.match(text)
        self.assertIsNotNone(found, f"No command matched: {text}")
        command, match = found  # type: ignore[misc]
        self.assertIn(command.command_id, self.actions, f"No action for {command.command_id}")
        self.actions[command.command_id](**{
            key: value for key, value in match.groupdict().items() if value is not None
        })
        return command.command_id

    def test_profile_phrases_win_over_generic_focus(self) -> None:
        self.assertEqual(self._match("prebaci na profil Ana"), "user_switch")
        self.assertEqual(self.published["user.switch"][-1], {"name": "Ana"})
        self.assertEqual(self.published["focus"], [])

        self.assertEqual(self._match("Promijeni profil Marko"), "user_switch")
        self.assertEqual(self.published["user.switch"][-1], {"name": "Marko"})

        self.assertEqual(self._match("switch to profile Ivan"), "user_switch")
        self.assertEqual(self.published["user.switch"][-1], {"name": "Ivan"})

    def test_save_delete_and_speech_phrases(self) -> None:
        self.assertEqual(self._match("sačuvaj profil Ana"), "user_save")
        self.assertEqual(self.published["user.save"][-1], {"name": "Ana"})
        self.assertEqual(self._match("sačuvaj profil"), "user_save")
        self.assertEqual(self.published["user.save"][-1], {"name": ""})
        self.assertEqual(self._match("obriši profil Ana"), "user_delete")
        self.assertEqual(self.published["user.delete"][-1], {"name": "Ana"})
        self.assertEqual(self._match("koristi govorni most NVDA"), "speech_delegate")
        self.assertEqual(self.published["speech.delegate"][-1], {"delegate": "NVDA"})
        self.assertEqual(self._match("koji glas"), "speech_status")
        self.assertEqual(self.published["speech.status.request"], [{}])


class DelegateHelperTests(unittest.TestCase):
    def test_normalize_and_cycle(self) -> None:
        self.assertEqual(normalize_delegate("NVDA"), "nvda")
        self.assertEqual(normalize_delegate("lokalno"), "off")
        self.assertEqual(normalize_delegate("pyttsx3"), "off")
        self.assertEqual(normalize_delegate("nepoznato"), "")
        self.assertEqual(next_delegate("auto"), "nvda")
        self.assertEqual(next_delegate("orca"), "off")
        self.assertEqual(next_delegate("off"), "auto")
        self.assertEqual(next_delegate("nepoznato"), "nvda")

    def test_apply_updates_config_and_module(self) -> None:
        bus = EventBus()
        applied: List[Any] = []
        bus.subscribe("module.configure", lambda topic, payload: applied.append(payload))
        config: Dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))
        self.assertEqual(apply_delegate(bus, config, "koristi Orca"), "")
        self.assertEqual(apply_delegate(bus, config, "orca"), "orca")
        self.assertEqual(config["modules"]["reader"]["speech_delegate"], "orca")
        self.assertEqual(applied, [{"module": "reader", "settings": {"speech_delegate": "orca"}}])


class UserProfileControlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.TemporaryDirectory()
        self.bus = EventBus()
        self.service = UserProfiles(self.bus, str(Path(self.root.name) / "users.json"))
        self.states: List[Any] = []
        self.bus.subscribe("user.state", lambda topic, payload: self.states.append(payload))

    def tearDown(self) -> None:
        self.service.shutdown()
        self.bus.clear()
        self.root.cleanup()

    def test_next_name_wraps_and_empty_registry(self) -> None:
        self.assertEqual(self.service.next_name(), "")
        self.service.snapshot("Ana", [])
        self.service.snapshot("Ivan", [])
        self.assertEqual(self.service.names(), ["Ana", "Ivan"])
        self.assertEqual(self.service.next_name(), "Ana")
        self.service.switch("ana")
        self.assertEqual(self.service.next_name(), "Ivan")
        self.service.switch("ivan")
        self.assertEqual(self.service.next_name(), "Ana")

    def test_unnamed_save_overwrites_active_person(self) -> None:
        self.service.snapshot("Ana", [])
        self.service.switch("ana")
        self.bus.publish("user.save", {"name": ""})
        self.assertEqual(self.service.names(), ["Ana"])
        self.assertEqual(self.states[-1]["name"], "Ana")


class HotkeyRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        from PyQt6.QtWidgets import QApplication

        self.app = QApplication.instance() or QApplication([])
        self.config = json.loads(json.dumps(DEFAULT_CONFIG))
        ModuleManager.config_for = staticmethod(
            lambda module_id: self.config["modules"].setdefault(module_id, {})
        )
        self.bus = EventBus()
        self.manager = ModuleManager(self.bus, factories_from_specs(discover_specs()))
        self.hotkeys = HotkeyManager(self.bus, self.config["hotkeys"])
        self.bridge = QtEventBridge(self.bus)
        self.services: Dict[str, Any] = {"user_profiles": FakeProfiles()}
        self.window = MainWindow(
            self.bus, self.manager, self.hotkeys, self.config, self.bridge, lambda: None, self.services
        )
        self.events: Dict[str, List[Any]] = {}
        for topic in ("user.switch", "speech.delegate", "module.configure", "reader.say"):
            self.events[topic] = []
            self.bus.subscribe(
                topic,
                lambda t, payload, bucket=self.events[topic]: bucket.append(payload),
            )

    def tearDown(self) -> None:
        self.bridge.close()
        self.hotkeys.stop()
        self.manager.shutdown()
        self.window.close()
        self.bus.clear()

    def test_new_hotkeys_are_configured_without_conflicts(self) -> None:
        self.assertEqual(self.config["hotkeys"]["user_next"], "alt+shift+k")
        self.assertEqual(self.config["hotkeys"]["speech_cycle"], "alt+shift+v")
        self.assertEqual(self.hotkeys.validate(), [])
        self.assertIn("user_next", self.hotkeys.bindings)
        self.assertIn("speech_cycle", self.hotkeys.bindings)

    def test_user_next_hotkey_publishes_switch(self) -> None:
        self.window._on_hotkey({"action": "user_next"})
        self.assertEqual(self.events["user.switch"], [{"name": "Marko"}])

    def test_speech_cycle_hotkey_persists_and_configures(self) -> None:
        self.window._on_hotkey({"action": "speech_cycle"})
        self.assertEqual(self.config["modules"]["reader"]["speech_delegate"], "nvda")
        self.assertEqual(
            self.events["module.configure"][-1],
            {"module": "reader", "settings": {"speech_delegate": "nvda"}},
        )
        self.assertIn("Govorni most: nvda.", [e["text"] for e in self.events["reader.say"]])
        self.window._on_hotkey({"action": "speech_cycle"})
        self.assertEqual(self.config["modules"]["reader"]["speech_delegate"], "orca")
        self.window._on_hotkey({"action": "speech_cycle"})
        self.window._on_hotkey({"action": "speech_cycle"})
        self.assertEqual(self.config["modules"]["reader"]["speech_delegate"], "auto")

    def test_reader_panel_reflects_applied_delegate(self) -> None:
        panel = self.window.panels["reader"]
        panel.set_speech_status({"delegate": "orca", "backend": "orca", "external": True})
        self.assertEqual(panel.delegate_combo.currentText(), "orca")
        self.assertIn("orca", panel.voice_label.text())


class FakeProfiles:
    def next_name(self) -> str:
        return "Marko"

    def list_payload(self) -> Dict[str, Any]:
        return {"users": [{"id": "marko", "name": "Marko"}], "active": "marko"}


if __name__ == "__main__":
    unittest.main()
