"""Offline tests for local OCR, routines and the evaluation chart.

No camera, microphone, screen capture, Tesseract binary or real input injection
is used: every external boundary is replaced with a small fake.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

from core.action_executor import ActionResult
from core.event_bus import EventBus
from core.metrics import Metrics
from core.ocr import OcrEngine, OcrWord
from core.routines import RoutineManager
from modules.app_control.adapter import AppControl


class Collector:
    def __init__(self, bus: EventBus, topic: str) -> None:
        self.events: List[Dict[str, Any]] = []
        self._unsubscribe = bus.subscribe(
            topic,
            lambda t, p: self.events.append(p if isinstance(p, dict) else {"value": p}),
        )

    def close(self) -> None:
        self._unsubscribe()


class FakeBackend:
    name = "qt"

    def elements(self) -> list[Any]:
        return []


class FakeOcr:
    def __init__(self) -> None:
        self.words = [OcrWord("Sačuvaj", 10, 20, 80, 30, 95.0)]
        self.settings: Dict[str, Any] = {}

    def recognize(self, image: Any = None) -> list[OcrWord]:
        return self.words

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)


class FakeExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Dict[str, Any]]] = []

    def execute(self, kind: str, **kwargs: Any) -> ActionResult:
        self.calls.append((kind, kwargs))
        return ActionResult(True, "fake")


class OcrRoutineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bus = EventBus()

    def tearDown(self) -> None:
        self.bus.clear()
        self.temp.cleanup()

    # ------------------------------------------------------------------
    def test_ocr_engine_converts_words_and_handles_missing_binary(self) -> None:
        warnings = Collector(self.bus, "system.warning")
        engine = OcrEngine(self.bus, languages="bos+eng", min_confidence=40)
        with (
            patch.object(OcrEngine, "binary_available", return_value=True),
            patch.object(OcrEngine, "module_available", return_value=True),
            patch.object(engine, "installed_languages", return_value=["bos", "eng"]),
        ):
            self.assertEqual(engine.effective_languages(), "bos+eng")
            self.assertTrue(engine.available())
        engine.configure({"languages": "hrv", "min_confidence": 120})
        self.assertEqual(engine.languages, "hrv")
        self.assertEqual(engine.min_confidence, 100.0)
        with patch.object(engine, "recognize", return_value=[OcrWord("Zdravo", 1, 2, 3, 4, 88.0)]):
            elements = engine.elements()
        self.assertEqual(elements[0]["label"], "Zdravo")
        self.assertEqual(elements[0]["rect"], [1, 2, 3, 4])

        with (
            patch.object(OcrEngine, "binary_available", return_value=False),
            patch.object(OcrEngine, "module_available", return_value=False),
        ):
            self.assertFalse(engine.available())
            self.assertEqual(engine.recognize(), [])
        self.assertTrue(any("Local OCR unavailable" in item["message"] for item in warnings.events))
        warnings.close()

    def test_app_control_adds_ocr_target_and_clicks_its_centre(self) -> None:
        tree = Collector(self.bus, "ui.tree")
        module = AppControl(
            self.bus,
            {
                "ocr_enabled": True,
                "ocr_languages": "bos+hrv+srp_latn+eng",
                "ocr_min_confidence": 30,
            },
        )
        module._ocr = FakeOcr()
        module._executor = FakeExecutor()
        with patch("modules.screen_reader.backends.create_backend", return_value=FakeBackend()):
            module.refresh(background=False)
        self.assertTrue(tree.events)
        self.assertEqual(tree.events[-1]["elements"][0]["backend"], "ocr")
        self.assertEqual(module.resolve("sačuvaj").label, "Sačuvaj")
        module.invoke_named("Sačuvaj")
        kind, kwargs = module._executor.calls[0]
        self.assertEqual(kind, "click")
        self.assertEqual(kwargs["x"], 50)
        self.assertEqual(kwargs["y"], 35)
        self.assertIn("OCR", module.health()["details"])
        module.shutdown()
        tree.close()

    def test_routines_save_run_trigger_and_clear(self) -> None:
        path = self.root / "routines.json"
        manager = RoutineManager(self.bus, str(path), check_interval_s=1)
        self.bus.publish(
            "routine.save",
            {
                "name": "jutro",
                "routine": {
                    "name": "Jutarnji režim",
                    "trigger": {"type": "manual"},
                    "steps": [
                        {"kind": "module", "action": "start", "module": "reader"},
                        {"kind": "say", "text": "Dobro jutro."},
                    ],
                },
            },
        )
        self.assertIn("jutro", manager.names())
        self.assertTrue(path.exists())

        module_events = Collector(self.bus, "module.start")
        say_events = Collector(self.bus, "reader.say")
        done = Collector(self.bus, "routine.done")
        self.assertEqual(manager.run("jutro", background=False), 2)
        self.assertEqual(module_events.events[0]["module"], "reader")
        self.assertTrue(any("Dobro jutro" in item["text"] for item in say_events.events))
        self.assertEqual(done.events[-1]["executed"], 2)

        called: list[str] = []
        manager.run = lambda name, background=True: called.append(name) or 1  # type: ignore[assignment]
        manager.save_routine(
            "editor",
            {"trigger": {"type": "app", "app": "Editor"}, "steps": [{"kind": "say", "text": "ok"}]},
        )
        self.bus.publish("app.focused", {"name": "Editor"})
        self.assertEqual(called, ["editor"])

        manager.clear()
        self.assertEqual(manager.names(), [])
        self.assertFalse(path.exists())
        manager.shutdown()
        for collector in (module_events, say_events, done):
            collector.close()

    def test_routine_steps_are_validated_to_known_kinds(self) -> None:
        manager = RoutineManager(self.bus, str(self.root / "routines.json"))
        manager.save_routine(
            "mixed",
            {
                "trigger": {"type": "nonsense"},
                "steps": [{"kind": "say", "text": "ok"}, {"kind": "unknown"}],
            },
        )
        routine = manager.get("mixed")
        assert routine is not None
        self.assertEqual(routine["trigger"]["type"], "manual")
        self.assertEqual(len(routine["steps"]), 2)
        self.assertEqual(manager.run("mixed", background=False), 2)
        manager.shutdown()


class ChartAndSettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.temp = tempfile.TemporaryDirectory()
        self.bus = EventBus()

    def tearDown(self) -> None:
        self.bus.clear()
        self.temp.cleanup()

    def test_settings_dialog_preserves_every_configured_hotkey(self) -> None:
        from main import DEFAULT_CONFIG
        from PyQt6.QtWidgets import QApplication

        from ui.settings_dialog import SettingsDialog

        app = QApplication.instance() or QApplication([])
        dialog = SettingsDialog(DEFAULT_CONFIG["hotkeys"], DEFAULT_CONFIG["general"])
        values = dialog.values()
        self.assertEqual(set(values), set(DEFAULT_CONFIG["hotkeys"]))
        self.assertEqual(values["routine_run"], "alt+shift+u")
        self.assertTrue(dialog.validate())
        dialog.close()
        self.assertIsNotNone(app)

    def test_metrics_chart_uses_same_series_as_report(self) -> None:
        from PyQt6.QtWidgets import QApplication

        from ui.system_panels import MetricsChart

        app = QApplication.instance() or QApplication([])
        metrics = Metrics(self.bus)
        self.bus.publish("voice.command", {"command": "klikni"})
        self.bus.publish("eye.click", {})
        data = metrics.chart_data()
        chart = MetricsChart()
        chart.set_data(data["labels"], data["values"])
        self.assertEqual(chart.values[:2], [1, 1])
        self.assertEqual(len(chart.labels), 5)
        chart.close()
        metrics.shutdown()
        self.assertIsNotNone(app)

    def test_config_file_and_defaults_stay_in_sync(self) -> None:
        from main import DEFAULT_CONFIG, ROOT

        saved = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))

        def keys(value: Any, prefix: str = "") -> set[str]:
            result: set[str] = set()
            if isinstance(value, dict):
                for key, child in value.items():
                    path = f"{prefix}.{key}" if prefix else str(key)
                    result.add(path)
                    result.update(keys(child, path))
            return result

        self.assertEqual(keys(DEFAULT_CONFIG), keys(saved))
        self.assertIn("routines.enabled", keys(saved))
        self.assertIn("modules.app_control.ocr_enabled", keys(saved))


if __name__ == "__main__":
    unittest.main()
