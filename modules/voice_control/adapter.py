"""VoiceControl -- offline Vosk recognition with pluggable commands.

The worker thread never blocks Qt.  Final recognition hypotheses are parsed
as JSON (Vosk output), published on the bus and matched against the
:class:`CommandRegistry`.  Language support is simply a model-path setting:
``vosk-model-small-sr-rs-0.15``, ``vosk-model-small-hr-0.22``,
``vosk-model-small-bs-0.22``, etc. from https://alphacephei.com/vosk/models
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from core.errors import DependencyMissingError, DeviceUnavailableError
from core.module_base import ModuleBase
from core.services import SERVICES
from core.wake_word import WakeWordGate

from .commands import CommandContext, CommandRegistry, default_actions

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "model_path": "",
    "language": "sr-RS",
    "device_index": None,
    "samplerate": 16000,
    "blocksize": 8000,
    "use_grammar": False,
    # When grammar is on, labels from the live accessibility tree can be added
    # to it ("klikni <ime>"), so users can speak controls they actually see.
    "dynamic_grammar": True,
    # "Learn my voice" raises/lowers the acceptance threshold locally.
    "adaptive_confidence": False,
    "min_confidence": 0.45,
    "continuous": True,
    "commands": None,  # None => use built-in command set
    # Hands-free activation: with wake_word on, Vosk listens for "hey dashboard"
    # (or a custom phrase) and only passes speech after it to the command
    # registry.  No extra microphone, model or network call is involved.
    "wake_word": False,
    "wake_phrases": ["hey dashboard", "hello dashboard"],
    "wake_timeout_s": 6.0,
}


class VoiceControl(ModuleBase):
    """Vosk-backed hands-free navigation adapter."""

    module_id = "voice"
    display_name = "Voice Control"
    description = "Offline speech recognition (Vosk) with customisable spoken commands."
    CAPABILITIES = ("voice", "keyboard", "commands")

    def __init__(self, bus: Any, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(bus, config)
        self.registry = CommandRegistry(self.settings.get("commands") or None)
        self._stream: Any = None
        self._recognizer: Any = None
        self._wake_recognizer: Any = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._last_transcript = ""
        self._model: Any = None
        self._dynamic_phrases: list[str] = []
        self._wake = WakeWordGate(
            self.settings.get("wake_phrases"), float(self.settings.get("wake_timeout_s", 6.0))
        )
        self._unsubscribe = (
            bus.subscribe("ui.tree", self._on_tree),
            bus.subscribe("voice.learn_request", self._on_learn_request),
        )

    # ------------------------------------------------------------------
    # ModuleBase API
    # ------------------------------------------------------------------
    def default_settings(self) -> Dict[str, Any]:
        return dict(DEFAULTS)

    def _build_recognizer(self, cfg: Dict[str, Any]) -> Any:
        """Build a Vosk recogniser, adding live UI labels to the grammar."""

        from vosk import KaldiRecognizer

        phrases: list[str] = []
        if cfg.get("use_grammar"):
            phrases = self.registry.phrases_for_grammar()
            if cfg.get("dynamic_grammar"):
                phrases.extend(self._dynamic_phrases)
            # Vosk grammars are case-insensitive and duplicated phrases are
            # harmless, but de-duplicating keeps the grammar small.
            phrases = list(dict.fromkeys(p for p in phrases if p))
            if not phrases:
                self.bus.warning(
                    "Voice Control",
                    "No literal grammar phrases available; using free dictation instead.",
                )
        recognizer = (
            KaldiRecognizer(self._model, float(cfg["samplerate"]), json.dumps(phrases))
            if phrases
            else KaldiRecognizer(self._model, float(cfg["samplerate"]))
        )
        recognizer.SetWords(False)
        return recognizer

    def _build_wake_recognizer(self, cfg: Dict[str, Any]) -> Any:
        """Tiny grammar recogniser that only listens for the activation phrase.

        Keeping it separate from the command recogniser means commands with
        free-text arguments ("sačuvaj profil Ana") keep working in wake mode;
        a single grammar would restrict Vosk to literal phrases only.
        """

        from vosk import KaldiRecognizer

        phrases = list(dict.fromkeys(str(p) for p in (cfg.get("wake_phrases") or [])))
        if not phrases:
            phrases = list(self._wake.DEFAULT_PHRASES)
        recognizer = KaldiRecognizer(
            self._model, float(cfg["samplerate"]), json.dumps(phrases)
        )
        recognizer.SetWords(False)
        return recognizer

    def _on_tree(self, topic: str, payload: Any) -> None:
        """Collect accessible control names for dynamic command grammar."""

        if not isinstance(payload, dict) or not self.effective_settings().get("dynamic_grammar"):
            return
        labels: list[str] = []
        for item in payload.get("elements", []) or []:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label") or item.get("name") or "").strip()
            if label and label not in labels:
                labels.append(label)
        self._dynamic_phrases = ["klikni " + label.casefold() for label in labels[:60]]
        cfg = self.effective_settings()
        if self.is_running and self._model is not None and cfg.get("use_grammar"):
            try:
                self._recognizer = self._build_recognizer(cfg)
                self.bus.publish("voice.grammar", {"phrases": len(self.registry.phrases_for_grammar()) + len(self._dynamic_phrases)})
            except Exception as exc:  # grammar refresh must not stop listening
                self.bus.warning("Voice Control", f"Dynamic grammar refresh failed: {exc}")

    def _on_learn_request(self, topic: str, payload: Any) -> None:
        """Map the last misheard phrase to the phrase the user just spoke."""

        adaptation = SERVICES.get("voice_adaptation")
        if adaptation is None:
            self.bus.warning("Voice Control", "Voice adaptation service is not available.")
            return
        intended = payload.get("text", "") if isinstance(payload, dict) else str(payload or "")
        adaptation.learn(self._last_transcript, str(intended or ""))

    def start(self) -> None:
        privacy = SERVICES.get("privacy")
        if privacy is not None and privacy.needs_consent("microphone"):
            raise DependencyMissingError(
                "Microphone consent",
                "Open Privacy & consent and allow the microphone before starting Voice Control.",
            )
        cfg = self.effective_settings()
        model_path = str(cfg.get("model_path") or "").strip()
        if model_path:
            candidate = Path(model_path).expanduser()
            if not candidate.is_absolute():
                # Relative paths are resolved against the project root so the
                # dashboard keeps working when the folder is moved.
                candidate = Path(__file__).resolve().parents[2] / candidate
            model_path = str(candidate)
        if not model_path or not os.path.isdir(model_path):
            raise DependencyMissingError(
                "Vosk speech model",
                "Download a model from https://alphacephei.com/vosk/models, unpack it and set "
                "Model path in Voice Control settings (e.g. vosk-model-small-en-us-0.15). "
                "Vosk has no official Serbian/Croatian/Bosnian models; use English commands with it.",
            )
        try:
            from vosk import KaldiRecognizer, Model, SetLogLevel
        except Exception as exc:
            raise DependencyMissingError("vosk", "Run: pip install vosk") from exc
        try:
            import sounddevice as sd
        except Exception as exc:
            raise DependencyMissingError("sounddevice", "Run: pip install sounddevice") from exc

        SetLogLevel(-1)
        self._stop_event.clear()
        try:
            self._model = Model(model_path)
            self._recognizer = self._build_recognizer(cfg)
            self._wake_recognizer = (
                self._build_wake_recognizer(cfg) if cfg.get("wake_word") else None
            )
        except Exception as exc:
            raise DependencyMissingError(
                f"Vosk model at {model_path}", f"Could not load the model: {exc}"
            ) from exc
        self.bus.publish("privacy.indicator", {"kind": "microphone", "active": True})

        def audio_callback(
            indata: Any, frames: int, time_info: Any, status: Any
        ) -> None:
            if self._stop_event.is_set():
                return
            if status:
                self.bus.warning("Voice Control", f"Audio input: {status}")
            try:
                recognizer = self._recognizer
                if recognizer is None:
                    return
                data = indata.tobytes()
                wake_recognizer = self._wake_recognizer
                if wake_recognizer is not None and wake_recognizer.AcceptWaveform(data):
                    phrase = str(
                        json.loads(wake_recognizer.Result()).get("text", "")
                    ).strip()
                    if phrase:
                        self._wake.arm()
                        self._wake.last_wake = phrase
                        self.bus.publish("voice.wake", {"phrase": phrase})
                        self.bus.publish("reader.say", {"text": "Slušam."})
                if recognizer.AcceptWaveform(data):
                    self._on_final(recognizer.Result())
                else:
                    partial = json.loads(recognizer.PartialResult()).get("partial", "")
                    if partial:
                        self.emit("voice.transcript", {"text": partial, "final": False})
            except Exception as exc:  # keep the audio callback alive
                self.bus.error("Voice Control", f"Recognition error: {exc}", exc)

        try:
            device = cfg.get("device_index")
            kwargs: Dict[str, Any] = {
                "samplerate": int(cfg["samplerate"]),
                "blocksize": int(cfg["blocksize"]),
                "dtype": "int16",
                "channels": 1,
                "callback": audio_callback,
            }
            if device not in (None, "", "default"):
                kwargs["device"] = int(device)
            self._stream = sd.RawInputStream(**kwargs)
            self._stream.start()
        except Exception as exc:
            raise DeviceUnavailableError(
                "microphone", f"Check OS microphone permissions and device settings ({exc})."
            ) from exc
        self.log.info("Voice control started with model %s", model_path)

    def stop(self) -> None:
        self._stop_event.set()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # pragma: no cover
                pass
            self._stream = None
        self._recognizer = None
        self._wake_recognizer = None
        self._wake.disarm()
        self._model = None
        self.bus.publish("privacy.indicator", {"kind": "microphone", "active": False})

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        if "commands" in settings:
            self.registry.load(settings["commands"] or [])
        cfg = self.effective_settings()
        if any(key in settings for key in ("wake_phrases", "wake_timeout_s")):
            self._wake.configure(settings.get("wake_phrases"), settings.get("wake_timeout_s"))
        if self.is_running and self._model is not None and any(
            key in settings
            for key in (
                "use_grammar", "dynamic_grammar", "samplerate", "min_confidence",
                "wake_word", "wake_phrases",
            )
        ):
            try:
                self._recognizer = self._build_recognizer(cfg)
            except Exception as exc:  # keep the old recogniser if rebuild fails
                self.bus.warning("Voice Control", f"Could not update grammar: {exc}")
        if self.is_running and self._model is not None and "wake_word" in settings:
            try:
                self._wake_recognizer = (
                    self._build_wake_recognizer(cfg) if cfg.get("wake_word") else None
                )
            except Exception as exc:
                self.bus.warning("Voice Control", f"Could not update wake word: {exc}")
        adaptation = SERVICES.get("voice_adaptation")
        if adaptation is not None and "min_confidence" in settings:
            adaptation.threshold = float(cfg["min_confidence"])
            adaptation.save()
        self.emit("voice.settings", {"settings": cfg})
        self.bus.publish(
            "voice.commands",
            {"commands": self.registry.to_config(), "phrases": self.registry.phrases_for_grammar()},
        )

    # ------------------------------------------------------------------
    def _on_final(self, raw_result: str) -> None:
        try:
            parsed = json.loads(raw_result)
            text = str(parsed.get("text", "")).strip()
            # Vosk does not expose a single confidence value in every version.
            # Prefer it when present; otherwise use a modest word-based proxy.
            confidence = parsed.get("confidence")
            if confidence is None:
                confidence = 0.9 if text else 0.0
        except (json.JSONDecodeError, AttributeError):
            text, confidence = raw_result.strip(), 0.9
        if not text:
            return
        with self._lock:
            self._last_transcript = text
        self.emit("voice.transcript", {"text": text, "final": True, "source": "vosk"})
        if self.effective_settings().get("wake_word"):
            # The wake recogniser arms the gate on a separate audio branch.
            # Drop ambient speech and the wake prefix itself from command text.
            text = self._wake.strip(text)
            if not self._wake.is_armed() or not text:
                return
        if self.effective_settings().get("adaptive_confidence"):
            adaptation = SERVICES.get("voice_adaptation")
            if adaptation is not None:
                text, accepted = adaptation.apply(text, float(confidence))
                if not accepted:
                    self.emit("voice.review", {"text": text, "confidence": confidence})
                    return
        match = self.registry.match(text)
        if match is None:
            self.emit("voice.unmatched", {"text": text})
            return
        command, regex_match = match
        context = CommandContext(bus=self.bus, actions=default_actions(self.bus))
        self.emit("voice.command", {"command": command.command_id, "text": text})
        action = command.action
        try:
            if action.startswith("toggle:"):
                self.bus.publish("module.toggle", {"module": action.split(":", 1)[1]})
            elif action == "stop":
                self.bus.publish("module.toggle", {"module": self.module_id})
            else:
                args: tuple[Any, ...] = ()
                if regex_match.groupdict():
                    groups = regex_match.groupdict()
                    args = (groups.get("text") or groups.get("target") or "",)
                context.act(action, *args)
            # One wake phrase arms one command burst; re-arm explicitly next time.
            if self.effective_settings().get("wake_word"):
                self._wake.disarm()
        except Exception as exc:
            self.bus.error("Voice Control", f"Command '{command.command_id}' failed: {exc}", exc)

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()

    @property
    def last_transcript(self) -> str:
        with self._lock:
            return self._last_transcript
