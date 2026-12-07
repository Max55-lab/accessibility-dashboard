"""Voice command parsing plus local speech-to-text backends.

Parsing is pure and tested. Recognition needs one optional engine installed on
this computer: whisper.cpp (a binary plus a model file) or openai-whisper.
There is deliberately no online recognizer, so recorded audio never leaves the
machine.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

WHISPER_CPP_NAMES = ("whisper-cli", "whisper-cpp")

# The on-screen command keypad: the same commands without a microphone or an engine.
# Each entry is (button label, the phrase that is parsed exactly as if it were spoken).
VOICE_KEYPAD: tuple[tuple[str, str], ...] = (
    ("Read what I copied", "read this"),
    ("Click", "click"),
    ("Tab", "tab"),
    ("Back tab", "back tab"),
    ("Enter", "enter"),
    ("Space", "space"),
    ("Escape", "escape"),
    ("Scroll up", "scroll up"),
    ("Scroll down", "scroll down"),
    ("Big keyboard", "keyboard"),
    ("One-key scanning", "scan"),
    ("Tutorial & help", "help"),
    ("Lock (twice)", "lock"),
    ("Stop everything", "stop"),
)


@dataclass(frozen=True)
class VoiceIntent:
    action: str
    argument: str = ""


_FILLERS = ("please", "nexus", "hey", "okay", "ok")


def parse_command(text: str, custom: Optional[dict] = None) -> VoiceIntent:
    """Turn a spoken sentence into one intent. Never raises.

    ``custom`` maps a phrase the user added to the text it should type; it is
    checked after the built-in commands, so it can never shadow "stop".
    """
    cleaned = " ".join((text or "").lower().replace(",", " ").split()).strip(".!?")
    if not cleaned:
        return VoiceIntent("unknown")
    words = cleaned.split()
    while words and words[0] in _FILLERS:
        words.pop(0)
    cleaned = " ".join(words)
    if not cleaned:
        return VoiceIntent("unknown")

    if cleaned in ("stop", "stop everything", "stop all", "halt", "emergency stop"):
        return VoiceIntent("stop_all")
    if cleaned in ("read", "read this", "read that", "read it", "read clipboard", "read copied text"):
        return VoiceIntent("read_clipboard")
    if cleaned in ("click", "click here", "left click"):
        return VoiceIntent("click")
    if cleaned in ("keyboard", "show keyboard", "open keyboard", "big keyboard"):
        return VoiceIntent("keyboard")
    if cleaned in ("scan", "scanning", "start scanning", "one key"):
        return VoiceIntent("scan")
    if cleaned in ("help", "what can i say", "commands"):
        return VoiceIntent("help")
    if cleaned in ("lock", "lock everything", "panic"):
        return VoiceIntent("lock")
    if cleaned in ("tab", "next", "next item", "press tab"):
        return VoiceIntent("key", "tab")
    if cleaned in ("back tab", "previous", "previous item", "shift tab"):
        return VoiceIntent("key", "shift+tab")
    if cleaned in ("enter", "press enter", "return"):
        return VoiceIntent("key", "enter")
    if cleaned in ("space", "press space"):
        return VoiceIntent("key", "space")
    if cleaned in ("escape", "cancel", "close"):
        return VoiceIntent("key", "esc")
    if cleaned.startswith("scroll "):
        direction = cleaned.split(" ", 1)[1]
        if direction.startswith("up"):
            return VoiceIntent("scroll", "up")
        if direction.startswith("down"):
            return VoiceIntent("scroll", "down")
    if cleaned.startswith("type "):
        return VoiceIntent("type", text.strip()[5:])
    for prefix in ("open ", "launch ", "start ", "go to "):
        if cleaned.startswith(prefix):
            return VoiceIntent("open_app", cleaned[len(prefix):].strip())
    lookup = {
        " ".join(str(k).lower().replace(",", " ").split()).strip(".!?"): str(v)
        for k, v in (custom or {}).items()
        if str(k).strip()
    }
    if cleaned in lookup:
        return VoiceIntent("type", lookup[cleaned])
    return VoiceIntent("unknown")


# Actions that are hard to undo, so the phrase has to be said twice.
CONFIRM_ACTIONS = frozenset({"lock"})


def needs_confirmation(intent: VoiceIntent) -> bool:
    """True when the action needs a repeated phrase before it runs."""
    return intent.action in CONFIRM_ACTIONS


def whisper_cpp_exe() -> Optional[str]:
    """Path of the whisper.cpp binary under any of its published names."""
    for name in WHISPER_CPP_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def voice_availability() -> str:
    """One line saying what voice input can do on this computer."""
    backends = available_backends()
    if backends:
        return "speech engines found: " + ", ".join(backends)
    return "no speech engine - the on-screen command keypad works without one (F10)"


def available_backends() -> list[str]:
    found: list[str] = []
    if whisper_cpp_exe():
        found.append("whisper.cpp")
    try:
        import whisper  # noqa: F401

        found.append("openai-whisper")
    except Exception:
        pass
    return found


def _run(cmd: list[str], timeout: int = 120) -> Tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except Exception as exc:
        return 1, str(exc)


def _recognize_whisper_cpp(wav: str) -> Tuple[str, str]:
    exe = whisper_cpp_exe()
    if not exe:
        return "", "whisper.cpp binary not found"
    model = Path(__file__).resolve().parents[2] / "models" / "ggml-base.en.bin"
    if not model.exists():
        return "", f"whisper.cpp needs a model file at {model}"
    code, out = _run([exe, "-m", str(model), "-f", wav, "-nt"])
    if code != 0:
        return "", out.strip() or "whisper.cpp failed"
    return out.strip(), ""


def _recognize_openai_whisper(wav: str) -> Tuple[str, str]:
    try:
        import whisper  # type: ignore
    except Exception:
        return "", "openai-whisper not installed"
    try:
        model = whisper.load_model("base")
        result = model.transcribe(wav, language="en")
        return str(result.get("text", "")).strip(), ""
    except Exception as exc:
        return "", str(exc)


def recognize_file(wav_path: str) -> Tuple[str, str]:
    """Return (text, error) from the best local engine available."""
    path = Path(wav_path)
    if not path.exists():
        return "", "No recording found."
    errors: list[str] = []
    for name, fn in (
        ("whisper.cpp", _recognize_whisper_cpp),
        ("openai-whisper", _recognize_openai_whisper),
    ):
        text, err = fn(str(path))
        if text:
            return text, ""
        if err:
            errors.append(f"{name}: {err}")
    try:
        path.unlink()
    except Exception:
        pass
    return "", "No speech engine could transcribe this. " + " | ".join(errors[:2])


def supported_commands_text() -> str:
    return (
        "Say: \"open <app name>\", \"read this\", \"click\", \"scroll down\", \"scroll up\", "
        "\"tab\", \"back tab\", \"enter\", \"space\", \"escape\", \"type <words>\", "
        "\"keyboard\", \"scan\", \"stop\"."
    )
