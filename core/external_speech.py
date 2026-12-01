"""Delegate dashboard announcements to a screen reader the user already runs.

A blind user who already runs NVDA, JAWS, Orca or VoiceOver must not hear two
voices at once.  This module detects an active screen reader and routes
``reader.say`` text to it instead of starting a second, local TTS engine.

Supported paths::

    NVDA       nvdaControllerClient.dll  (nvdaController_speakText)  -- Windows
    Orca       D-Bus org.gnome.Orca1.Service.SpeakMessage            -- Linux
    JAWS /     process detected -> local speech is suppressed; the external
    VoiceOver  reader already announces our accessible widget labels

JAWS and VoiceOver have no public remote speak API.  For messages explicitly
marked ``critical`` (emergency stop, safety lock, errors), the bridge can hand
them back to the local TTS engine so they are never lost; ordinary messages
stay silent to avoid a second voice.  NVDA/Orca keep their real controller
paths and never receive a duplicate local announcement.

If an external reader is detected but delegation fails, ``SpeechBridge.speak()``
returns ``False`` so the caller can fall back to local TTS -- silence is worse
than a duplicated voice.  The module has no Qt import and degrades to a no-op
on platforms where neither API exists.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

PROBE_TTL_S = 15.0
ORCA_SERVICE = "org.gnome.Orca1.Service"
ORCA_PATH = "/org/gnome/Orca1/Service"
ORCA_SPEECH_PATH = "/org/gnome/Orca1/Service/SpeechManager"

PROCESS_NAMES = {
    "nvda": ("nvda.exe",),
    "jaws": ("jaws.exe", "fwdsrv64.exe", "fwdsrv.exe"),
    "voiceover": ("voiceover",),
    "orca": ("orca", "orca-bin"),
}

#: Ordered so a hotkey can cycle through every mode deterministically.
DELEGATE_MODES = ("auto", "nvda", "orca", "off")

_DELEGATE_ALIASES = {
    "lokalno": "off",
    "lokalni": "off",
    "local": "off",
    "pyttsx3": "off",
    "automatski": "auto",
    "auto": "auto",
}


def normalize_delegate(value: Any) -> str:
    """Map spoken/hotkey text to a supported mode; '' means 'unknown'."""

    text = str(value or "").strip().casefold()
    return _DELEGATE_ALIASES.get(text, text if text in DELEGATE_MODES else "")


def next_delegate(value: Any) -> str:
    """Return the next mode in ``DELEGATE_MODES`` after ``value``."""

    current = normalize_delegate(value) or "auto"
    index = DELEGATE_MODES.index(current)
    return DELEGATE_MODES[(index + 1) % len(DELEGATE_MODES)]


def apply_delegate(bus: Any, config: Dict[str, Any], value: Any) -> str:
    """Persist and apply a delegate mode; returns '' for an unknown value.

    Used by both the ``speech.delegate`` bus topic (voice commands) and the
    global hotkey, so there is one authoritative way to change the voice.
    """

    mode = normalize_delegate(value)
    if not mode:
        return ""
    reader_cfg = config.setdefault("modules", {}).setdefault("reader", {})
    reader_cfg["speech_delegate"] = mode
    bus.publish("module.configure", {"module": "reader", "settings": {"speech_delegate": mode}})
    return mode


class SpeechBackend:
    """Minimal interface every external reader adapter implements."""

    name = "none"

    def available(self) -> bool:
        return False

    def speak(self, text: str) -> bool:
        return False

    def cancel(self) -> None:
        return None


class SilentBackend(SpeechBackend):
    """Suppress local speech; the external reader handles accessible output."""

    def __init__(self, name: str) -> None:
        self.name = name

    def available(self) -> bool:
        return True

    def speak(self, text: str) -> bool:
        return True

    def cancel(self) -> None:
        return None


class NVDABackend(SpeechBackend):
    """NVDA controller client loaded through ``ctypes`` (offline, local RPC)."""

    name = "nvda"

    def __init__(self, dll_path: str = "") -> None:
        self.dll_path = str(dll_path or "")
        self._dll: Any = None
        self._test: Any = None
        self._speak: Any = None
        self._cancel: Any = None
        self._probed_at = 0.0
        self._usable = False
        self._load()

    def _candidates(self) -> list[Path]:
        found: list[Path] = []
        if self.dll_path:
            found.append(Path(self.dll_path).expanduser())
        env = os.environ.get("NVDA_CONTROLLER_CLIENT_DLL", "")
        if env:
            found.append(Path(env).expanduser())
        roots = [
            Path(sys.executable).resolve().parent,
            Path(__file__).resolve().parents[1],
            Path(__file__).resolve().parents[1] / "assets",
        ]
        if sys.platform == "win32":
            for variable in ("ProgramFiles(x86)", "ProgramFiles"):
                base = os.environ.get(variable, "")
                if base:
                    roots.append(Path(base) / "NVDA")
        for root in roots:
            found.append(root / "nvdaControllerClient.dll")
        return found

    def _load(self) -> None:
        import ctypes

        for path in self._candidates():
            if not path.is_file():
                continue
            try:
                dll = ctypes.CDLL(str(path))
                test = dll.nvdaController_testIfRunning
                speak = dll.nvdaController_speakText
                cancel = dll.nvdaController_cancelSpeech
            except (OSError, AttributeError, TypeError):
                continue
            speak.argtypes = [ctypes.c_wchar_p]
            speak.restype = ctypes.c_int
            for function in (test, cancel):
                function.argtypes = []
                function.restype = ctypes.c_int
            self._dll, self._test, self._speak, self._cancel = dll, test, speak, cancel
            break

    def available(self) -> bool:
        if self._test is None:
            return False
        now = time.monotonic()
        if now - self._probed_at < PROBE_TTL_S:
            return self._usable
        self._probed_at = now
        try:
            # 0 means NVDA is running and reachable on the desktop session.
            self._usable = int(self._test()) == 0
        except Exception:  # pragma: no cover - RPC failure
            self._usable = False
        return self._usable

    def speak(self, text: str) -> bool:
        if self._speak is None or not self.available():
            return False
        try:
            return int(self._speak(str(text))) == 0
        except Exception:  # pragma: no cover - RPC failure
            return False

    def cancel(self) -> None:
        if self._cancel is None:
            return
        try:
            self._cancel()
        except Exception:  # pragma: no cover - RPC failure
            pass


class OrcaBackend(SpeechBackend):
    """Orca remote controller over D-Bus; uses the ``gdbus`` CLI when present."""

    name = "orca"

    def __init__(self, timeout_s: float = 1.5) -> None:
        self.timeout = timeout_s
        self._gdbus = shutil.which("gdbus")
        self._probed_at = 0.0
        self._usable = False

    def _call(self, method: str, *args: str, path: str = ORCA_PATH) -> bool:
        if not self._gdbus:
            return False
        argv = [
            self._gdbus,
            "call",
            "--session",
            "--dest",
            ORCA_SERVICE,
            "--object-path",
            path,
            "--method",
            method,
            *args,
        ]
        try:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0 and "Error:" not in result.stderr

    def available(self) -> bool:
        now = time.monotonic()
        if now - self._probed_at < PROBE_TTL_S:
            return self._usable
        self._probed_at = now
        self._usable = self._call("org.gnome.Orca1.Service.GetVersion")
        return self._usable

    def speak(self, text: str) -> bool:
        if not self.available():
            return False
        # SpeakMessage is speech-only; PresentMessage would also hijack the
        # braille display, which Orca already manages for accessible widgets.
        return self._call("org.gnome.Orca1.Service.SpeakMessage", str(text))

    def cancel(self) -> None:
        # InterruptSpeech takes no arguments (Orca remote-controller commands).
        self._call(
            "org.gnome.Orca1.SpeechManager.InterruptSpeech",
            path=ORCA_SPEECH_PATH,
        )


def _process_running(name: str) -> bool:
    """Best-effort process check without requiring ``psutil``."""

    candidates = PROCESS_NAMES.get(name, (name,))
    try:
        if sys.platform == "win32":
            for candidate in candidates:
                result = subprocess.run(
                    ["tasklist", "/FI", f"IMAGENAME eq {candidate}", "/FO", "CSV", "/NH"],
                    capture_output=True,
                    text=True,
                    timeout=2,
                    check=False,
                )
                if candidate.casefold() in result.stdout.casefold():
                    return True
        else:
            result = subprocess.run(
                ["ps", "-eo", "comm"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            running = result.stdout.casefold()
            if any(candidate.casefold() in running for candidate in candidates):
                return True
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - no ps/tasklist
        pass
    return False


class SpeechBridge:
    """Chooses one external reader and routes speech to it.

    ``delegate`` is one of ``auto`` (default), ``nvda``, ``orca`` or ``off``.
    ``auto`` tries the real NVDA/Orca APIs first and falls back to a silent
    backend if a reader is running but cannot be controlled from this process.
    ``critical_local_fallback`` lets critical messages use local TTS only for
    JAWS/VoiceOver, which have no public speak API.
    """

    # Lets SpeechEngine pass the ``critical`` keyword without introspection.
    supports_critical = True

    def __init__(self, bus: Any, settings: Optional[Dict[str, Any]] = None) -> None:
        self.bus = bus
        self.settings: Dict[str, Any] = {
            "delegate": "auto",
            "nvda_dll": "",
            "critical_local_fallback": True,
        }
        if settings:
            self.settings.update(settings)
        self._backends: Dict[str, SpeechBackend] = {}
        self._active: Optional[SpeechBackend] = None

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        self._active = None  # force re-detection with the new settings
        self._backends.clear()

    def _backend(self, name: str) -> SpeechBackend:
        if name not in self._backends:
            if name == "nvda":
                self._backends[name] = NVDABackend(str(self.settings.get("nvda_dll", "")))
            elif name == "orca":
                self._backends[name] = OrcaBackend()
            elif name in ("jaws", "voiceover"):
                self._backends[name] = SilentBackend(name)
        return self._backends[name]

    def detect(self) -> Optional[SpeechBackend]:
        """Return the active backend, or None when local TTS should be used."""

        preference = str(self.settings.get("delegate", "auto")).casefold()
        if preference == "off":
            self._active = None
            return None
        if self._active is not None and self._active.available():
            return self._active
        candidates = [preference] if preference in ("nvda", "orca") else ["nvda", "orca"]
        for name in candidates:
            backend = self._backend(name)
            if backend.available():
                self._active = backend
                return backend
        # A reader may be running without its controller DLL/D-Bus binding.
        # Muting local speech still solves the "two voices" problem.
        for name in ("nvda", "orca", "jaws", "voiceover"):
            if _process_running(name):
                backend = SilentBackend(name)
                self._active = backend
                return backend
        self._active = None
        return None

    def _needs_critical_fallback(self, backend: SpeechBackend, critical: bool) -> bool:
        """Only JAWS/VoiceOver silent delegates need a local critical voice."""

        return bool(
            critical
            and self.settings.get("critical_local_fallback", True)
            and isinstance(backend, SilentBackend)
            and backend.name in ("jaws", "voiceover")
        )

    def speak(self, text: str, critical: bool = False) -> bool:
        """Speak through the external reader; False means 'use local TTS'.

        Critical messages are returned to the caller only when the detected
        reader cannot speak them itself (JAWS/VoiceOver).  NVDA/Orca still own
        the audio channel, so there is no duplicated voice.
        """

        if not text or str(self.settings.get("delegate", "auto")).casefold() == "off":
            return False
        backend = self.detect()
        if backend is None:
            return False
        if self._needs_critical_fallback(backend, critical):
            self.bus.publish(
                "speech.critical_fallback",
                {"backend": backend.name, "text": text},
            )
            return False
        try:
            done = backend.speak(text)
        except Exception as exc:  # a broken API must never block announcements
            self.bus.warning("Speech bridge", f"{backend.name} failed: {exc}")
            return False
        if done:
            self.bus.publish("speech.delegated", {"backend": backend.name, "text": text})
        return bool(done)

    def cancel(self) -> None:
        if self._active is not None:
            try:
                self._active.cancel()
            except Exception:  # pragma: no cover
                pass

    def status(self) -> Dict[str, Any]:
        backend = self.detect()
        return {
            "delegate": str(self.settings.get("delegate", "auto")),
            "backend": backend.name if backend is not None else "local",
            "external": backend is not None,
            "critical_local_fallback": bool(self.settings.get("critical_local_fallback", True)),
        }

    def close(self) -> None:
        self.cancel()
        self._active = None
        self._backends.clear()
