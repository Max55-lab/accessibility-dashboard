"""Regression tests for defects found while exercising the running app.

Each test fails on the previous implementation and documents the expected
behaviour: invalid numeric config is rejected instead of crashing startup,
form labels match across ``E-mail``/``E mail`` spellings without ``KeyError``,
per-run routine cancellation is isolated, CSV exports neutralise formulas and
a stale cross-modal confirmation cannot survive an emergency lock.
"""

from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, List

from core.config_tools import validate_config
from core.event_bus import EventBus
from core.form_filler import FormFiller
from core.hotkey_manager import HotkeyManager
from core.metrics import Metrics
from core.routines import RoutineManager
from core.safety import SafetyGuard


class NumericConfigValidationTests(unittest.TestCase):
    def test_startup_numeric_strings_are_rejected(self) -> None:
        problems = validate_config(
            {
                "general": {
                    "idle_timeout_s": 300,
                    "input_cooldown_ms": "abc",
                    "ui_scale_percent": "big",
                },
                "modules": {
                    "voice": {"min_confidence": "high"},
                    "app_control": {"ocr_min_confidence": "x"},
                    "eye": {"fps": "fast"},
                },
                "routines": {"check_interval_s": "ten"},
            }
        )
        for key in (
            "input_cooldown_ms",
            "ui_scale_percent",
            "min_confidence",
            "ocr_min_confidence",
            "fps",
            "check_interval_s",
        ):
            self.assertTrue(
                any(key in problem for problem in problems),
                f"no problem reported for {key}: {problems}",
            )

    def test_booleans_are_not_accepted_as_numbers(self) -> None:
        problems = validate_config({"general": {"input_cooldown_ms": True}})
        self.assertTrue(any("input_cooldown_ms" in item for item in problems))

    def test_confidence_and_volume_ranges(self) -> None:
        problems = validate_config(
            {"modules": {"voice": {"min_confidence": 2}, "reader": {"volume": -1}}}
        )
        self.assertTrue(any("min_confidence" in item for item in problems))
        self.assertTrue(any("volume" in item for item in problems))

    def test_load_config_falls_back_to_backup_on_bad_number(self) -> None:
        import main as app_main

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"general": {"input_cooldown_ms": "abc", "language": "bs-BA"}}),
                encoding="utf-8",
            )
            cfg.with_suffix(".json.bak").write_text(
                json.dumps({"general": {"language": "en"}}), encoding="utf-8"
            )
            loaded = app_main.load_config(cfg)
            self.assertEqual(loaded["general"]["language"], "en")
            self.assertEqual(
                loaded["general"]["input_cooldown_ms"],
                app_main.DEFAULT_CONFIG["general"]["input_cooldown_ms"],
            )


class FormFillerNormalisationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bus = EventBus()
        self.temp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.temp.name) / "forms.json")
        self.filler = FormFiller(self.bus, self.path)

    def tearDown(self) -> None:
        self.filler.shutdown()
        self.bus.clear()
        self.temp.cleanup()

    def test_hyphen_and_space_match_without_keyerror(self) -> None:
        self.filler.set_value("E-mail", "ana@example.org", persist=False)
        self.filler.update_tree([{"label": "E mail:", "name": "E mail"}])
        found = self.filler.match("E mail")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found[1], "ana@example.org")
        self.assertEqual(self.filler.suggestions(), [])
        self.assertEqual(self.filler.fill(), 1)

    def test_unknown_label_returns_none_instead_of_raising(self) -> None:
        self.filler.set_value("E-mail", "ana@example.org", persist=False)
        self.filler.update_tree([{"label": "Telefon"}])
        self.assertIsNone(self.filler.match("Telefon"))


class RoutineCancellationTests(unittest.TestCase):
    def test_routine_lookup_is_case_and_space_insensitive(self) -> None:
        bus = EventBus()
        with tempfile.TemporaryDirectory() as tmp:
            manager = RoutineManager(bus, str(Path(tmp) / "routines.json"))
            manager.save_routine("Jutro", {"steps": [{"kind": "say", "text": "ok"}]})
            self.assertIsNotNone(manager.get("jutro"))
            self.assertIsNotNone(manager.get("  JUTRO  "))
            self.assertEqual(manager.run("JUTRO", background=False), 1)
            self.assertTrue(manager.delete("  jutro "))
            self.assertEqual(manager.names(), [])
            manager.shutdown()
        bus.clear()

    def test_second_routine_does_not_clear_first_cancellation(self) -> None:
        bus = EventBus()
        said: List[str] = []

        def _on_say(topic: str, payload: Any) -> None:
            if isinstance(payload, dict):
                said.append(str(payload.get("text", "")))

        bus.subscribe("reader.say", _on_say)
        with tempfile.TemporaryDirectory() as tmp:
            manager = RoutineManager(
                bus, str(Path(tmp) / "routines.json"), check_interval_s=1
            )
            manager.save_routine(
                "A",
                {"steps": [{"kind": "delay", "seconds": 0.6}, {"kind": "say", "text": "A-ran"}]},
            )
            manager.save_routine("B", {"steps": [{"kind": "say", "text": "B-ran"}]})
            manager.run("A")
            time.sleep(0.05)
            manager.cancel()
            manager.run("B")
            time.sleep(0.9)
            manager.shutdown()
        self.assertNotIn("A-ran", said)
        self.assertIn("B-ran", said)


class CsvExportSafetyTests(unittest.TestCase):
    def test_task_names_cannot_inject_spreadsheet_formulas(self) -> None:
        bus = EventBus()
        metrics = Metrics(bus)
        metrics.start_task("=1+1")
        metrics.finish_task()
        metrics.start_task("-2+3")
        metrics.finish_task()
        metrics.start_task("normal task")
        metrics.finish_task()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.csv"
            metrics.export_csv(target)
            text = target.read_text(encoding="utf-8")
        metrics.shutdown()
        bus.clear()
        self.assertIn("task:'=1+1", text)
        self.assertIn("task:'-2+3", text)
        self.assertIn("task:normal task", text)
        self.assertNotIn("task:=1+1", text)


class SimulationRestartTests(unittest.TestCase):
    def test_restart_uses_a_fresh_stop_token(self) -> None:
        from core.simulation import SimulationMode

        bus = EventBus()
        simulation = SimulationMode(bus, [{"text": "demo", "seconds": 0.01}])
        simulation.start()
        first_token = simulation._stop
        time.sleep(0.02)
        simulation.stop()
        simulation.start()
        # The old worker must stay cancelled; only a new run may clear its own
        # token, otherwise the previous demo would resume in parallel.
        self.assertTrue(first_token.is_set())
        self.assertIsNot(simulation._stop, first_token)
        simulation.stop()
        simulation.shutdown()
        bus.clear()


class CorruptLocalStateTests(unittest.TestCase):
    def test_live_threshold_with_bad_type_is_ignored(self) -> None:
        from core.voice_adaptation import VoiceAdaptation

        with tempfile.TemporaryDirectory() as tmp:
            bus = EventBus()
            adaptation = VoiceAdaptation(bus, str(Path(tmp) / "voice_adapt.json"))
            before = adaptation.threshold
            bus.publish("voice.threshold", {"threshold": "high"})
            self.assertEqual(adaptation.threshold, before)
            adaptation.shutdown()
            bus.clear()

    def test_voice_adaptation_tolerates_bad_json_values(self) -> None:
        from core.voice_adaptation import VoiceAdaptation

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice_adapt.json"
            path.write_text(
                json.dumps(
                    {
                        "threshold": "high",
                        "samples": "many",
                        "corrections": ["not", "a", "mapping"],
                    }
                ),
                encoding="utf-8",
            )
            bus = EventBus()
            adaptation = VoiceAdaptation(bus, str(path))
            self.assertEqual(adaptation.threshold, 0.45)
            self.assertEqual(adaptation.samples, 0)
            self.assertEqual(adaptation.corrections, {})
            adaptation.shutdown()
            bus.clear()


class RoutineStepDisplayTests(unittest.TestCase):
    def test_bad_delay_value_does_not_crash_the_step_list(self) -> None:
        from ui.extended_panels import describe_step

        self.assertEqual(describe_step({"kind": "delay", "seconds": "abc"}), "Wait 0 s")
        self.assertEqual(describe_step({"kind": "delay", "seconds": 2}), "Wait 2 s")


class PrivacyDeleteAllTests(unittest.TestCase):
    def test_cleared_services_do_not_recreate_empty_files(self) -> None:
        from core.context_profiles import ContextProfiles
        from core.privacy import PrivacyManager
        from core.services import SERVICES

        snapshot = dict(SERVICES._services)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            form_path = root / "assets" / "form_values.json"
            context_path = root / "assets" / "context_profiles.json"
            form_path.write_text('{"Ime": "Ana"}', encoding="utf-8")
            context_path.write_text('{"editor": {"eye": {"dwell_ms": 800}}}', encoding="utf-8")
            bus = EventBus()
            try:
                filler = FormFiller(bus, str(form_path))
                contexts = ContextProfiles(bus, context_path)
                SERVICES.register("form_filler", filler)
                SERVICES.register("context_profiles", contexts)
                privacy = PrivacyManager(bus, {"general": {}}, root=root)
                removed = privacy.delete_all()
                self.assertIn("assets/form_values.json", removed)
                self.assertIn("assets/context_profiles.json", removed)
                self.assertFalse(form_path.exists())
                self.assertFalse(context_path.exists())
                filler.shutdown()
                contexts.shutdown()
                privacy.shutdown()
            finally:
                SERVICES._services.clear()
                SERVICES._services.update(snapshot)
                bus.clear()


class HotkeyRepeatTests(unittest.TestCase):
    def test_held_key_fires_only_once_until_release(self) -> None:
        bus = EventBus()
        manager = HotkeyManager(bus, {"emergency_stop": "alt+shift+x"})
        fired: List[Any] = []
        bus.subscribe("hotkey.pressed", lambda topic, payload: fired.append(payload))
        self.assertIsNone(manager._dispatch("alt"))
        self.assertIsNone(manager._dispatch("shift"))
        self.assertEqual(manager._dispatch("x"), "emergency_stop")
        self.assertIsNone(manager._dispatch("x"))  # OS key-repeat
        self.assertEqual(len(fired), 1)
        manager._pressed.discard("x")  # key release
        self.assertEqual(manager._dispatch("x"), "emergency_stop")
        self.assertEqual(len(fired), 2)
        bus.clear()


class CrossModalStateTests(unittest.TestCase):
    def test_lock_clears_stale_cross_modal_request(self) -> None:
        bus = EventBus()
        guard = SafetyGuard(bus, {"confirm_destructive": True})
        confirmed: List[Any] = []
        bus.subscribe("safety.confirmed", lambda topic, payload: confirmed.append(payload))
        guard.request_cross_modal("izbriši sve")
        self.assertIsNotNone(guard._cross_modal)
        guard.lock(True)
        self.assertIsNone(guard._cross_modal)
        guard.lock(False)
        bus.publish("safety.cross_modal", {"description": "izbriši sve"})
        self.assertEqual(confirmed, [])
        guard.shutdown()
        bus.clear()

    def test_mismatched_confirmation_keeps_the_waiting_request(self) -> None:
        bus = EventBus()
        guard = SafetyGuard(bus, {"confirm_destructive": True})
        confirmed: List[Any] = []
        bus.subscribe("safety.confirmed", lambda topic, payload: confirmed.append(payload))
        guard.request_cross_modal("izbriši sve")
        bus.publish("safety.cross_modal", {"description": "nešto drugo"})
        self.assertEqual(guard._cross_modal, "izbriši sve")
        self.assertEqual(confirmed, [])
        bus.publish("safety.cross_modal", {"description": "izbriši sve"})
        self.assertEqual(len(confirmed), 1)
        self.assertIsNone(guard._cross_modal)
        guard.shutdown()
        bus.clear()


if __name__ == "__main__":
    unittest.main()
