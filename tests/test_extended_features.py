"""Offline tests for the extended use cases added after the first release.

Everything here is local and deterministic: no camera, microphone, screen or
network access.  Temporary files are used for every persisted service.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List

from core.action_executor import ActionExecutor
from core.action_history import ActionHistory
from core.audit_log import AuditLog
from core.config_tools import export_bundle, import_bundle
from core.dynamic_help import DynamicHelp
from core.event_bus import EventBus
from core.form_filler import FormFiller, normalize_label
from core.gaze_keyboard import GazeKeyboard
from core.metrics import Metrics
from core.privacy import PrivacyManager
from core.safety import SafetyGuard
from core.simulation import SimulationMode
from core.task_recorder import TaskRecorder
from core.voice_adaptation import VoiceAdaptation
from modules.screen_reader.backends import AccessibilityElement, read_headings, read_table


class Collector:
    """Small helper: collect bus payloads for a topic."""

    def __init__(self, bus: EventBus, topic: str) -> None:
        self.events: List[Dict[str, Any]] = []
        self._unsubscribe = bus.subscribe(topic, lambda t, p: self.events.append(p if isinstance(p, dict) else {"value": p}))

    def close(self) -> None:
        self._unsubscribe()


class ExtendedServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bus = EventBus()

    def tearDown(self) -> None:
        self.bus.clear()
        self.temp.cleanup()

    # ------------------------------------------------------------------
    def test_task_recorder_replays_typed_text_exactly(self) -> None:
        recorder = TaskRecorder(self.bus, str(self.root / "tasks.json"))
        executed = Collector(self.bus, "action.execute")
        self.bus.publish(
            "action.executed",
            {
                "action": "type",
                "module": "voice",
                "ok": True,
                "description": "Type: Zdravo svete",
                "params": {"text": "Zdravo svete"},
            },
        )
        recorder.start("demo")
        self.bus.publish(
            "action.executed",
            {
                "action": "type",
                "module": "voice",
                "ok": True,
                "description": "Type: Zdravo svete",
                "params": {"text": "Zdravo svete"},
            },
        )
        recorder.stop()
        self.assertEqual(recorder.names(), ["demo"])
        steps = recorder.timeline("demo")
        self.assertEqual(steps[0]["at_seconds"], 0.0)
        self.assertTrue(recorder.replay("demo", announce=False) >= 1)
        self.assertEqual(executed.events[0]["kwargs"]["text"], "Zdravo svete")
        recorder.shutdown()
        executed.close()

    def test_task_recorder_skips_failed_actions(self) -> None:
        recorder = TaskRecorder(self.bus, str(self.root / "tasks.json"))
        recorder.start("t")
        self.bus.publish("action.failed", {"action": "click", "ok": False})
        self.assertEqual(recorder.stop(), [])

    def test_audit_log_is_append_only_and_exportable(self) -> None:
        audit = AuditLog(self.bus, str(self.root / "audit.jsonl"))
        self.bus.publish("action.executed", {"action": "click", "ok": True})
        self.bus.publish("voice.command", {"command": "open"})
        entries = audit.entries()
        self.assertEqual([entry["topic"] for entry in entries], ["action.executed", "voice.command"])
        target = self.root / "export.jsonl"
        self.assertEqual(audit.export(target), 2)
        self.assertEqual(audit.export_csv(self.root / "export.csv"), 2)
        audit.clear()
        self.assertEqual(audit.entries(), [])
        audit.shutdown()

    def test_privacy_consent_and_delete_all(self) -> None:
        config: Dict[str, Any] = {"general": {}, "modules": {"eye": {"calibration": {"x": 1}}}}
        (self.root / "assets").mkdir()
        (self.root / "assets" / "audit.jsonl").write_text("old", encoding="utf-8")
        (self.root / "assets" / "gaze_words.json").write_text("[]", encoding="utf-8")
        (self.root / "assets" / "demo_capture.avi").write_bytes(b"avi")
        privacy = PrivacyManager(self.bus, config, root=self.root)
        self.assertTrue(privacy.needs_consent("camera"))
        self.bus.publish("privacy.consent", {"kind": "camera", "granted": True})
        self.assertFalse(privacy.needs_consent("camera"))
        self.assertTrue(config["general"]["consent_camera"])
        self.bus.publish("privacy.indicator", {"kind": "camera", "active": True})
        self.assertIn("KAMERA", privacy.indicator_text())
        removed = privacy.delete_all()
        self.assertIn("assets/audit.jsonl", removed)
        self.assertIn("assets/gaze_words.json", removed)
        self.assertIn("assets/demo_capture.avi", removed)
        self.assertFalse((self.root / "assets" / "audit.jsonl").exists())
        self.assertIsNone(config["modules"]["eye"]["calibration"])
        privacy.shutdown()

    def test_form_filler_matches_labels_and_publishes_intents(self) -> None:
        filler = FormFiller(self.bus, str(self.root / "forms.json"))
        filler.set_value("Ime", "Ana", persist=False)
        filler.update_tree(
            [
                {"label": "Ime:", "name": "Ime"},
                {"label": "Prezime", "name": "Prezime"},
            ]
        )
        self.assertEqual(normalize_label("E-mail:"), "e-mail")
        invocations = Collector(self.bus, "ui.invoke")
        actions = Collector(self.bus, "action.execute")
        self.assertEqual(filler.fill(), 1)
        self.assertEqual(invocations.events[0]["name"], "Ime:")
        self.assertEqual(actions.events[0]["kwargs"]["text"], "Ana")
        filler.shutdown()
        invocations.close()
        actions.close()

    def test_dynamic_help_is_contextual(self) -> None:
        helper = DynamicHelp(self.bus)
        self.bus.publish("app.focused", {"name": "Editor"})
        self.bus.publish("ui.tree", {"elements": [{"label": "Sačuvaj"}]})
        helper.update_commands([{"description": "Click a control", "enabled": True}])
        suggestions = helper.suggestions()
        self.assertIn("Active application: Editor", suggestions)
        self.assertTrue(any("Sačuvaj" in item for item in suggestions))
        published = Collector(self.bus, "help.suggestions")
        helper.announce()
        self.assertTrue(published.events)
        helper.shutdown()
        published.close()

    def test_metrics_csv_and_timeline(self) -> None:
        metrics = Metrics(self.bus)
        metrics.start_task("demo")
        metrics.finish_task()
        self.bus.publish("voice.command", {"command": "open"})
        data = metrics.snapshot()
        self.assertEqual(data["completed"], 1)
        self.assertEqual(len(metrics.timeline()), 1)
        chart = metrics.chart_data()
        self.assertEqual(chart["values"][0], 1)
        target = self.root / "report.csv"
        self.assertGreater(metrics.export_csv(target), 3)
        self.assertIn("completed_tasks", target.read_text(encoding="utf-8"))
        metrics.export_json(self.root / "report.json")
        metrics.clear()
        self.assertEqual(metrics.snapshot()["completed"], 0)
        metrics.shutdown()

    def test_safety_policy_blocklist_and_cross_modal(self) -> None:
        guard = SafetyGuard(self.bus, {"confirm_destructive": True})
        guard.set_policy(blocklist=["izbriši"], supervised=False)
        self.assertTrue(guard.is_blocked("izbriši sve"))
        blocked = Collector(self.bus, "safety.blocked")
        self.assertFalse(guard.allow("izbriši sve"))
        self.assertTrue(blocked.events)
        guard.set_policy(blocklist=[], allowlist=["sačuvaj"])
        self.assertFalse(guard.allow("izbriši sve"))
        self.assertTrue(guard.allow("sačuvaj dokument"))
        # Clear the allowlist before the cross-modal scenario: a blocked action
        # must never be confirmable through a second channel.
        guard.set_policy(blocklist=[], allowlist=[])
        confirmed = Collector(self.bus, "safety.confirmed")
        self.assertFalse(guard.allow("izbriši sve"))
        self.bus.publish("safety.cross_modal", {"description": "izbriši sve", "source": "switch"})
        self.assertEqual(len(confirmed.events), 1)
        guard.shutdown()
        blocked.close()
        confirmed.close()

    def test_profile_bundle_roundtrip(self) -> None:
        config = {
            "general": {"language": "bs-BA", "idle_timeout_s": 300},
            "hotkeys": {"settings": "ctrl+,"},
            "modules": {},
        }
        profiles = {"editor": {"eye": {"dwell_ms": 800}}}
        target = self.root / "bundle.json"
        export_bundle(target, config, profiles)
        loaded_config, loaded_profiles = import_bundle(target)
        self.assertEqual(loaded_config["general"]["language"], "bs-BA")
        self.assertEqual(loaded_profiles["editor"]["eye"]["dwell_ms"], 800)

    def test_voice_adaptation_learns_correction(self) -> None:
        adaptation = VoiceAdaptation(self.bus, str(self.root / "voice.json"))
        adaptation.threshold = 0.9
        adaptation.learn("otvori brom", "otvori chrome")
        text, accepted = adaptation.apply("otvori brom", 0.1)
        self.assertTrue(accepted)
        self.assertEqual(text, "otvori chrome")
        adaptation.threshold = 0.9
        _, accepted = adaptation.apply("nepoznato", 0.2)
        self.assertFalse(accepted)
        adaptation.shutdown()

    def test_gaze_keyboard_prediction(self) -> None:
        keyboard = GazeKeyboard(self.bus, str(self.root / "words.json"))
        keyboard.text = "kl"
        predictions = keyboard.predict()
        self.assertTrue(any(word.startswith("kl") for word in predictions))
        keyboard.append(" ")
        self.assertIn("kl", keyboard.custom_words)
        keyboard.clear()
        self.assertEqual(keyboard.text, "")
        keyboard.shutdown()

    def test_semantic_table_and_headings(self) -> None:
        elements = [
            AccessibilityElement("Naslov", "Heading1"),
            AccessibilityElement("Ime", "DataItem", rect=(10, 100, 80, 20)),
            AccessibilityElement("Ana", "DataItem", rect=(100, 100, 80, 20)),
            AccessibilityElement("Prezime", "DataItem", rect=(10, 120, 80, 20)),
            AccessibilityElement("Horvat", "DataItem", rect=(100, 120, 80, 20)),
        ]
        self.assertEqual(read_headings(elements), ["Naslov"])
        rows = read_table(elements)
        self.assertEqual(len(rows), 2)
        self.assertIn("Ime | Ana", rows[0])

    def test_simulation_emits_captions_without_input(self) -> None:
        done = threading.Event()
        captions: List[Dict[str, Any]] = []
        self.bus.subscribe("simulation.caption", lambda topic, payload: captions.append(payload))
        self.bus.subscribe("simulation.state", lambda topic, payload: done.set() if payload.get("running") is False and captions else None)
        simulation = SimulationMode(self.bus, [{"text": "Korak", "seconds": 0.01}])
        simulation.start()
        self.assertTrue(done.wait(1.0))
        self.assertTrue(any(item.get("text") == "Korak" for item in captions))
        simulation.shutdown()


class OffscreenWindowTests(unittest.TestCase):
    def test_window_constructs_with_all_extended_pages(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication

        from core.hotkey_manager import HotkeyManager
        from core.module_manager import ModuleManager
        from main import DEFAULT_CONFIG
        from modules.registry import factories_from_specs, discover_specs
        from ui.event_bridge import QtEventBridge
        from ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        bus = EventBus()
        config = json.loads(json.dumps(DEFAULT_CONFIG))
        ModuleManager.config_for = staticmethod(lambda module_id: config["modules"].setdefault(module_id, {}))
        manager = ModuleManager(bus, factories_from_specs(discover_specs()))
        hotkeys = HotkeyManager(bus, config["hotkeys"])
        bridge = QtEventBridge(bus)
        window = MainWindow(bus, manager, hotkeys, config, bridge, lambda: None, {})
        self.assertGreaterEqual(window.pages.count(), 15)
        self.assertIsNotNone(window.tasks_panel)
        self.assertIsNotNone(window.privacy_panel)
        self.assertIsNotNone(window.assistant_panel)
        self.assertIsNotNone(window.keyboard_panel)
        self.assertIsNotNone(window.routines_panel)
        bridge.close()
        hotkeys.stop()
        manager.shutdown()
        window.close()

    def test_default_config_contains_extended_keys(self) -> None:
        from main import DEFAULT_CONFIG

        general = DEFAULT_CONFIG["general"]
        for key in ("consent_camera", "consent_microphone", "allowlist", "blocklist", "supervised"):
            self.assertIn(key, general)
        for key in ("task_record", "help", "demo", "focus_mode", "rest_eyes"):
            self.assertIn(key, DEFAULT_CONFIG["hotkeys"])
        for module_id, key in (
            ("eye", "auto_recalibrate"),
            ("voice", "dynamic_grammar"),
            ("reader", "braille_enabled"),
            ("switch", "switch_source"),
        ):
            self.assertIn(key, DEFAULT_CONFIG["modules"][module_id])


if __name__ == "__main__":
    unittest.main()
