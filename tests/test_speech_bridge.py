"""Offline tests for delegating announcements to an external screen reader."""

from __future__ import annotations

import unittest
from typing import Any, Dict, List

from core.event_bus import EventBus
from core.external_speech import NVDABackend, OrcaBackend, SilentBackend, SpeechBridge
from modules.screen_reader.tts import SpeechEngine


class FakeLocalEngine:
    def __init__(self) -> None:
        self.calls: List[str] = []
        self.stopped = 0
        self.properties: Dict[str, Any] = {}

    def setProperty(self, key: str, value: Any) -> None:
        self.properties[key] = value

    def say(self, text: str) -> None:
        self.calls.append(text)

    def runAndWait(self) -> None:
        return None

    def stop(self) -> None:
        self.stopped += 1


class FakeExternal:
    def __init__(self, handled: bool = True) -> None:
        self.handled = handled
        self.spoken: List[str] = []
        self.cancelled = 0
        self.raises = False

    def speak(self, text: str) -> bool:
        if self.raises:
            raise RuntimeError("bridge broken")
        self.spoken.append(text)
        return self.handled

    def cancel(self) -> None:
        self.cancelled += 1


class BridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bus = EventBus()
        self.delegated: List[Dict[str, Any]] = []
        self.bus.subscribe(
            "speech.delegated",
            lambda topic, payload: self.delegated.append(payload),  # type: ignore[arg-type]
        )

    def test_off_never_delegates(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "off"})
        self.assertFalse(bridge.speak("test"))
        self.assertEqual(bridge.status()["backend"], "local")
        self.assertEqual(self.delegated, [])

    def test_nvda_backend_delegates_through_dll(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "nvda"})
        backend = NVDABackend()
        spoken: List[str] = []
        cancelled: List[int] = []
        backend._test = lambda: 0
        backend._speak = lambda text: spoken.append(text) or 0
        backend._cancel = lambda: cancelled.append(1)
        bridge._backends["nvda"] = backend

        self.assertTrue(bridge.speak("Dobro jutro"))
        self.assertEqual(spoken, ["Dobro jutro"])
        self.assertEqual(self.delegated[-1]["backend"], "nvda")
        bridge.cancel()
        self.assertEqual(cancelled, [1])

    def test_nvda_not_running_falls_back_to_local(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "nvda"})
        backend = NVDABackend()
        backend._test = lambda: 1717  # RPC_S_UNKNOWN_IF / NVDA not running
        backend._speak = lambda text: 0
        bridge._backends["nvda"] = backend
        self.assertFalse(bridge.speak("test"))

    def test_orca_delegates_through_dbus(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "orca"})
        backend = OrcaBackend()
        calls: List[tuple] = []
        backend._call = lambda method, *args, **kwargs: calls.append(  # type: ignore[assignment]
            (method, args, kwargs)
        ) or True
        bridge._backends["orca"] = backend

        self.assertTrue(bridge.speak("Otvori izbornik"))
        self.assertIn("SpeakMessage", str(calls[-1]))
        bridge.cancel()
        self.assertIn("InterruptSpeech", str(calls[-1]))
        self.assertEqual(self.delegated[-1]["backend"], "orca")

    def test_running_reader_without_api_mutes_local_speech(self) -> None:
        import core.external_speech as module

        original = module._process_running
        module._process_running = lambda name: name == "jaws"
        try:
            bridge = SpeechBridge(self.bus, {"delegate": "auto"})
            backend = bridge.detect()
            self.assertIsInstance(backend, SilentBackend)
            self.assertEqual(backend.name, "jaws")  # type: ignore[union-attr]
            self.assertTrue(bridge.speak("test"))
            self.assertEqual(self.delegated[-1]["backend"], "jaws")
        finally:
            module._process_running = original

    def test_broken_backend_falls_back_instead_of_silencing(self) -> None:
        bridge = SpeechBridge(self.bus, {"delegate": "orca"})
        backend = SilentBackend("orca")
        backend.speak = lambda text: (_ for _ in ()).throw(RuntimeError("dbus gone"))  # type: ignore[assignment]
        bridge._active = backend
        self.assertFalse(bridge.speak("test"))


class SpeechEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bus = EventBus()
        self.spoken: List[str] = []
        self.bus.subscribe(
            "reader.spoken",
            lambda topic, payload: self.spoken.append(payload["text"]),  # type: ignore[arg-type]
        )

    def _engine(self, external: Any) -> tuple[SpeechEngine, FakeLocalEngine]:
        engine = SpeechEngine(self.bus, external=external)
        local = FakeLocalEngine()
        engine._engine = local
        engine.available = True
        return engine, local

    def test_external_speech_skips_local_engine(self) -> None:
        external = FakeExternal(handled=True)
        engine, local = self._engine(external)
        engine.say("Preuzeto")
        self.assertEqual(external.spoken, ["Preuzeto"])
        self.assertEqual(local.calls, [])
        self.assertEqual(self.spoken, ["Preuzeto"])

    def test_no_external_reader_uses_local_engine(self) -> None:
        external = FakeExternal(handled=False)
        engine, local = self._engine(external)
        engine.say("Lokalno")
        self.assertEqual(local.calls, ["Lokalno"])
        self.assertEqual(self.spoken, ["Lokalno"])

    def test_broken_bridge_does_not_silence_announcements(self) -> None:
        external = FakeExternal(handled=True)
        external.raises = True
        engine, local = self._engine(external)
        engine.say("Hitno")
        self.assertEqual(local.calls, ["Hitno"])
        self.assertEqual(self.spoken, ["Hitno"])

    def test_disabled_tts_does_not_delegate(self) -> None:
        external = FakeExternal(handled=True)
        engine, _local = self._engine(external)
        engine.enabled = False
        engine.say("Ne govori")
        self.assertEqual(external.spoken, [])
        self.assertEqual(self.spoken, ["Ne govori"])

    def test_cancel_stops_both_voices(self) -> None:
        external = FakeExternal(handled=True)
        engine, local = self._engine(external)
        engine.cancel()
        self.assertEqual(external.cancelled, 1)
        self.assertEqual(local.stopped, 1)


if __name__ == "__main__":
    unittest.main()
