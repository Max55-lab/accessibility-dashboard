"""Offline tests for face-based profile selection (no camera, no network)."""

from __future__ import annotations

import json
import math
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Tuple

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.config_tools import validate_config
from core.event_bus import EventBus
from core.errors import DependencyMissingError
from core.face_profiles import (
    LANDMARK_INDICES,
    FaceProfiles,
    average,
    embedding,
    similarity,
)
from core.privacy import PrivacyManager
from core.services import SERVICES
from main import DEFAULT_CONFIG
from modules.eye_tracker.camera import GazeProcessor

ROOT = Path(__file__).resolve().parents[1]


def make_face(person: int = 0, shift: Tuple[float, float] = (0.0, 0.0), scale: float = 1.0):
    """Deterministic 478-point landmark set standing in for MediaPipe output."""

    points: List[Tuple[float, float]] = []
    for index in range(478):
        angle = index * 0.013
        x = 0.50 + 0.20 * math.cos(angle)
        y = 0.50 + 0.25 * math.sin(angle)
        if person:
            x += person * 0.12 * math.sin(index * 0.31)
            y += person * 0.10 * math.cos(index * 0.27)
        points.append((x * scale + shift[0], y * scale + shift[1]))
    return points


class FakeCamera:
    def __init__(self) -> None:
        self.reads = 0
        self.released = False

    def read(self) -> Tuple[bool, object]:
        self.reads += 1
        return True, object()

    def release(self) -> None:
        self.released = True


class FakeProcessor:
    def __init__(self, face=None) -> None:
        self.face = face if face is not None else make_face()

    def landmarks(self, frame: Any):
        return self.face

    def close(self) -> None:
        return None


class EmbeddingTests(unittest.TestCase):
    def test_landmark_indices_fit_both_mediapipe_apis(self) -> None:
        self.assertGreater(max(LANDMARK_INDICES), 450)
        self.assertLess(max(LANDMARK_INDICES), 468)  # legacy sets have 468 points

    def test_embedding_is_translation_and_scale_invariant(self) -> None:
        base = embedding(make_face())
        moved = embedding(make_face(shift=(0.11, -0.07), scale=1.4))
        self.assertIsNotNone(base)
        self.assertGreater(similarity(base, moved), 0.9999)

    def test_different_people_do_not_match(self) -> None:
        first = embedding(make_face(person=0))
        second = embedding(make_face(person=1))
        self.assertLess(similarity(first, second), 0.95)

    def test_average_and_short_landmark_sets_are_safe(self) -> None:
        self.assertIsNone(embedding(make_face()[:100]))
        self.assertIsNone(average([]))
        merged = average([embedding(make_face()), embedding(make_face(shift=(0.2, 0.1)))])
        self.assertGreater(similarity(merged, embedding(make_face())), 0.9999)

    def test_offline_processor_never_downloads_a_model(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            processor = GazeProcessor(
                model_path=str(Path(folder) / "missing.task"), allow_download=False
            )
            with self.assertRaises(DependencyMissingError) as caught:
                processor._ensure_model_file()
            self.assertIn("Offline", str(caught.exception))
            self.assertFalse((Path(folder) / "missing.task").exists())


class FaceProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "face_profiles.json"
        self.bus = EventBus()
        self.config = json.loads(json.dumps(DEFAULT_CONFIG))
        self.config["general"].update(
            {
                "face_profiles_enabled": True,
                "consent_camera": True,
                "face_samples": 1,
            }
        )
        self.switches: List[Dict[str, Any]] = []
        self.candidates: List[Dict[str, Any]] = []
        self.results: List[Dict[str, Any]] = []
        self.indicators: List[Dict[str, Any]] = []
        self.states: List[Dict[str, Any]] = []
        self.starts: List[Any] = []
        self.bus.subscribe("user.switch", lambda topic, payload: self.switches.append(payload))
        self.bus.subscribe("face.candidate", lambda topic, payload: self.candidates.append(payload))
        self.bus.subscribe("face.result", lambda topic, payload: self.results.append(payload))
        self.bus.subscribe("face.state", lambda topic, payload: self.states.append(payload))
        self.bus.subscribe(
            "privacy.indicator", lambda topic, payload: self.indicators.append(payload)
        )
        self.bus.subscribe("module.start", lambda topic, payload: self.starts.append(payload))
        self.fake_user = SimpleNamespace(users={"ana": {"name": "Ana"}}, active="ana")
        self.previous_user_service = SERVICES.get("user_profiles")
        self.previous_eye_service = SERVICES.get("eye")
        SERVICES.register("user_profiles", self.fake_user)
        SERVICES._services.pop("eye", None)  # no running camera unless a test adds one

    def tearDown(self) -> None:
        if self.previous_user_service is None:
            SERVICES._services.pop("user_profiles", None)
        else:
            SERVICES.register("user_profiles", self.previous_user_service)
        if self.previous_eye_service is None:
            SERVICES._services.pop("eye", None)
        else:
            SERVICES.register("eye", self.previous_eye_service)
        self.bus.clear()
        self.temp.cleanup()

    def make_service(self, camera_open=None, processor=None) -> FaceProfiles:
        return FaceProfiles(
            self.bus, self.config, self.path, processor=processor, camera_open=camera_open
        )

    def test_enroll_and_recognize_select_profile_without_starting_module(self) -> None:
        service = self.make_service()
        face = make_face()

        self.assertTrue(service.enroll("Ana", [face]))
        self.assertTrue(service.recognize([make_face(shift=(0.05, 0.03), scale=1.2)]))

        self.assertEqual(self.switches, [{"name": "ana"}])
        self.assertEqual(self.starts, [])
        self.assertEqual(self.results[-1]["name"], "ana")
        self.assertGreater(self.results[-1]["score"], 0.95)
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(list(payload["profiles"]), ["ana"])
        self.assertNotIn("image", json.dumps(payload).lower())

    def test_unknown_person_does_not_change_profile(self) -> None:
        service = self.make_service()
        service.enroll("Ana", [make_face()])
        self.assertEqual(service.recognize([make_face(person=1)]), "")
        self.assertEqual(self.switches, [])
        self.assertEqual(self.results[-1]["name"], "")
        self.assertLess(self.results[-1]["score"], 0.95)

    def test_enrol_requires_an_existing_person_profile(self) -> None:
        service = self.make_service()
        self.assertFalse(service.enroll("Ne postojeći", [make_face()]))
        self.assertEqual(service.profiles, {})

    def test_camera_requires_both_independent_opt_ins(self) -> None:
        camera = FakeCamera()
        service = self.make_service(camera_open=lambda index: camera, processor=FakeProcessor())

        self.config["general"]["face_profiles_enabled"] = False
        self.assertEqual(service.capture(), [])
        self.assertEqual(camera.reads, 0)

        self.config["general"]["face_profiles_enabled"] = True
        self.config["general"]["consent_camera"] = False
        self.assertEqual(service.capture(), [])
        self.assertEqual(camera.reads, 0)

        self.config["general"]["consent_camera"] = True
        self.assertEqual(len(service.capture()), 1)
        self.assertGreater(camera.reads, 0)
        self.assertTrue(camera.released)
        # The camera indicator is always switched off again, even on success.
        flags = [item.get("active") for item in self.indicators]
        self.assertEqual(flags.count(True), flags.count(False))
        self.assertGreaterEqual(flags.count(True), 1)

    def test_camera_error_clears_indicator(self) -> None:
        def fail(_index: int):
            raise DependencyMissingError("opencv-python", "not installed")

        service = self.make_service(camera_open=fail)
        self.assertEqual(service.capture(), [])
        self.assertEqual(self.indicators[-1], {"kind": "camera", "active": False})

    def test_startup_recognition_is_silent_unless_enabled(self) -> None:
        camera = FakeCamera()
        service = self.make_service(camera_open=lambda index: camera, processor=FakeProcessor())
        service.enroll("Ana", [make_face()])

        self.assertEqual(service.auto_recognize(), "")
        self.assertEqual(camera.reads, 0)
        self.assertEqual(self.switches, [])

        self.config["general"]["face_recognize_on_start"] = True
        self.config["general"]["face_confirm_on_start"] = False
        self.assertEqual(service.auto_recognize([make_face()]), "ana")
        self.assertEqual(self.switches, [{"name": "ana"}])
        self.assertEqual(self.starts, [])  # no device or module was started

    def test_startup_candidate_waits_for_confirmation(self) -> None:
        service = self.make_service()
        service.enroll("Ana", [make_face()])
        self.config["general"]["face_recognize_on_start"] = True
        self.config["general"]["face_confirm_on_start"] = True

        self.assertEqual(service.auto_recognize([make_face(shift=(0.03, 0.02))]), "")
        self.assertEqual(self.switches, [])
        self.assertEqual(len(self.candidates), 1)
        self.assertEqual(self.candidates[0]["name"], "ana")
        self.assertTrue(self.results[-1]["pending"])

        self.bus.publish("face.confirm", {"name": "ana", "accepted": False})
        self.assertEqual(self.switches, [])
        self.bus.publish("face.confirm", {"name": "ana", "accepted": True})
        self.assertEqual(self.switches, [{"name": "ana"}])
        self.assertEqual(self.starts, [])

    def test_bus_enroll_runs_off_the_publishing_thread(self) -> None:
        class SlowCamera(FakeCamera):
            def read(self) -> Tuple[bool, object]:
                time.sleep(0.12)
                return super().read()

        self.config["general"]["face_samples"] = 2
        camera = SlowCamera()
        service = self.make_service(camera_open=lambda index: camera, processor=FakeProcessor())
        done = threading.Event()
        self.bus.subscribe(
            "face.state",
            lambda topic, payload: done.set() if payload.get("profiles") else None,
        )

        started = time.monotonic()
        self.bus.publish("face.enroll", {"name": "Ana"})
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.2)  # camera work must not block the GUI thread
        self.assertTrue(done.wait(2))
        self.assertIn("ana", service.profiles)
        if service._worker is not None:
            service._worker.join(timeout=1)

    def test_running_eye_on_same_camera_blocks_capture(self) -> None:
        service = self.make_service()
        eye = SimpleNamespace(
            is_running=True, effective_settings=lambda: {"camera_index": 0}
        )
        SERVICES.register("eye", eye)

        self.assertFalse(service.enroll("Ana", [make_face()]))
        self.assertTrue(
            any("Eye Tracking" in str(state.get("message", "")) for state in self.states)
        )

        # A different camera index does not conflict.
        eye.effective_settings = lambda: {"camera_index": 1}
        self.assertTrue(service.enroll("Ana", [make_face()]))
        self.assertEqual(self.starts, [])

    def test_delete_and_bus_delete_remove_signatures(self) -> None:
        service = self.make_service()
        service.enroll("Ana", [make_face()])
        service.delete("ana")
        self.assertEqual(service.profiles, {})

        service.enroll("Ana", [make_face()])
        self.bus.publish("user.delete", {"name": "Ana"})
        self.assertEqual(service.profiles, {})
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["profiles"], {})

    def test_clear_and_privacy_delete_all_remove_face_file(self) -> None:
        service = self.make_service()
        service.enroll("Ana", [make_face()])
        service.clear()
        self.assertEqual(service.profiles, {})

        # Re-create the file at the shipped location and verify the shared
        # privacy reset removes it (the service path is injectable in tests).
        shared_path = Path(self.temp.name) / "assets" / "face_profiles.json"
        shared_path.parent.mkdir(parents=True, exist_ok=True)
        shared_path.write_text(
            json.dumps({"version": 1, "profiles": {"ana": {"name": "Ana", "embedding": [1.0]}}}),
            encoding="utf-8",
        )
        privacy = PrivacyManager(self.bus, self.config, root=Path(self.temp.name))
        removed = privacy.delete_all()
        self.assertIn("assets/face_profiles.json", removed)
        self.assertFalse(shared_path.exists())

    def test_enabled_bus_topic_updates_config(self) -> None:
        service = self.make_service()
        self.bus.publish("face.enabled", {"enabled": False})
        self.assertFalse(service.enabled)
        self.assertFalse(self.config["general"]["face_profiles_enabled"])
        self.bus.publish("face.enabled", {"enabled": True})
        self.assertTrue(service.enabled)

    def test_config_defaults_match_shipped_file(self) -> None:
        saved = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["general"], DEFAULT_CONFIG["general"])
        self.assertFalse(saved["general"]["face_profiles_enabled"])
        self.assertFalse(saved["general"]["face_recognize_on_start"])
        self.assertTrue(saved["general"]["face_confirm_on_start"])
        self.assertEqual(saved["general"]["face_match_threshold"], 0.95)
        self.assertEqual(saved["general"]["face_samples"], 5)

    def test_invalid_face_settings_are_reported(self) -> None:
        problems = validate_config(
            {
                "general": {
                    "face_match_threshold": 1.5,
                    "face_samples": 0,
                    "face_confirm_on_start": "yes",
                }
            }
        )
        self.assertTrue(any("face_match_threshold" in item for item in problems))
        self.assertTrue(any("face_samples" in item for item in problems))
        self.assertTrue(any("face_confirm_on_start" in item for item in problems))


class FacePanelTests(unittest.TestCase):
    def setUp(self) -> None:
        # Qt widgets are optional here: the service tests above must still run
        # on machines where PyQt6 cannot load (e.g. locked-down desktops).
        try:
            from PyQt6.QtWidgets import QApplication

            from ui.extended_panels import PrivacyPanel
        except ImportError as exc:  # pragma: no cover - platform dependent
            raise unittest.SkipTest(f"PyQt6 widgets unavailable: {exc}") from exc
        self.app = QApplication.instance() or QApplication([])
        self.bus = EventBus()
        self.config = json.loads(json.dumps(DEFAULT_CONFIG))
        self.config["general"]["consent_camera"] = True
        self.config["general"]["face_profiles_enabled"] = True
        self.services: Dict[str, Any] = {}
        self.panel = PrivacyPanel(self.bus, self.services, self.config)

    def tearDown(self) -> None:
        self.bus.clear()
        self.panel.close()

    def test_set_faces_updates_controls_without_echoing_toggles(self) -> None:
        events: List[Dict[str, Any]] = []
        self.bus.subscribe("face.enabled", lambda topic, payload: events.append(payload))
        self.panel.set_faces(
            {
                "enabled": True,
                "recognize_on_start": True,
                "confirm_on_start": True,
                "profiles": [{"id": "ana", "name": "Ana"}],
                "message": "Prepoznat: Ana.",
            }
        )
        self.assertTrue(self.panel.face_enabled.isChecked())
        self.assertTrue(self.panel.face_startup.isChecked())
        self.assertTrue(self.panel.face_confirm.isChecked())
        self.assertIn("Ana", self.panel.face_status.text())
        self.assertEqual(events, [])  # programmatic refresh must not toggle config

    def test_busy_state_disables_face_buttons(self) -> None:
        buttons = self.panel._face_buttons
        self.assertTrue(buttons)
        self.assertTrue(all(button.isEnabled() for button in buttons))
        self.panel.set_faces({"busy": True})
        self.assertFalse(any(button.isEnabled() for button in buttons))
        self.panel.set_faces({"busy": False})
        self.assertTrue(all(button.isEnabled() for button in buttons))

    def test_advanced_controls_write_config_without_restarting_anything(self) -> None:
        self.panel.face_threshold.setValue(0.92)
        self.panel.face_samples.setValue(7)
        self.assertEqual(self.config["general"]["face_match_threshold"], 0.92)
        self.assertEqual(self.config["general"]["face_samples"], 7)

    def test_enrol_button_respects_consent_before_opening_camera(self) -> None:
        published: List[str] = []
        self.bus.subscribe("face.enroll", lambda topic, payload: published.append("enrol"))
        self.panel.user_combo.addItem("Ana", "ana")
        self.panel.camera.setChecked(False)
        self.panel._face_enrol()
        self.assertEqual(published, [])
        self.assertIn("camera", self.panel.face_status.text())

        self.panel.camera.setChecked(True)
        self.panel._face_enrol()
        self.assertEqual(published, ["enrol"])


if __name__ == "__main__":
    unittest.main()
