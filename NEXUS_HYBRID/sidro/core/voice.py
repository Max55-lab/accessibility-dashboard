"""Voice command parsing plus local speech-to-text backends.

Parsing is pure and tested. Recognition needs one optional engine installed on
this computer: whisper.cpp (a binary plus a model file), faster-whisper or
openai-whisper. There is deliberately no online recognizer, so recorded audio
never leaves the machine.

Commands are understood in English and in Bosnian / Croatian / Serbian, with
or without diacritics ("otvori", "čitaj", "klikni", "skrolaj dolje", ...).
"""

from __future__ import annotations

import shutil
import subprocess
import threading
import unicodedata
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


# Words people naturally put in front of a command. Both languages on purpose.
_FILLERS = (
    "please",
    "nexus",
    "hey",
    "okay",
    "ok",
    "molim",
    "molim te",
    "hej",
    "ej",
    "dobro",
    "ajde",
)

_DIACRITICS = str.maketrans(
    {
        "č": "c",
        "ć": "c",
        "š": "s",
        "ž": "z",
        "đ": "d",
        "Č": "c",
        "Ć": "c",
        "Š": "s",
        "Ž": "z",
        "Đ": "d",
    }
)


def _fold(text: str) -> str:
    """Lowercase and remove diacritics, so 'čitaj' and 'citaj' match."""
    decomposed = unicodedata.normalize("NFKD", text.translate(_DIACRITICS))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def _norm(text: str) -> str:
    return " ".join(_fold(text).replace(",", " ").split()).strip(".!?")


def _strip_fillers(text: str) -> str:
    words = text.split()
    while words and _norm(words[0]) in _FILLERS:
        words.pop(0)
    return " ".join(words)


# (action, argument, all phrases). Longest, most specific commands first so
# "otvori tastaturu" is a keyboard command and not "open an app called tastaturu".
_MATCHES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "stop_voice",
        "",
        (
            "stop listening",
            "stop recording",
            "finish listening",
            "end listening",
            "prestani slusati",
            "zaustavi snimanje",
            "zavrsi snimanje",
            "kraj snimanja",
        ),
    ),
    (
        "stop_all",
        "",
        (
            "stop",
            "stop everything",
            "stop all",
            "halt",
            "emergency stop",
            "stani",
            "prestani",
            "zaustavi",
            "zaustavi sve",
            "stop sve",
        ),
    ),
    (
        "read_clipboard",
        "",
        (
            "read",
            "read this",
            "read that",
            "read it",
            "read clipboard",
            "read copied text",
            "citaj",
            "procitaj",
            "citaj ovo",
            "procitaj ovo",
            "citaj tekst",
            "procitaj tekst",
        ),
    ),
    (
        "keyboard",
        "",
        (
            "keyboard",
            "show keyboard",
            "open keyboard",
            "big keyboard",
            "tastatura",
            "otvori tastaturu",
            "velika tastatura",
            "prikazi tastaturu",
        ),
    ),
    (
        "scan",
        "",
        (
            "scan",
            "scanning",
            "start scanning",
            "one key",
            "skeniraj",
            "skeniranje",
            "jedna tipka",
            "jedna tipka skeniranje",
        ),
    ),
    (
        "help",
        "",
        (
            "help",
            "what can i say",
            "commands",
            "pomoc",
            "pomozi",
            "komande",
            "sta mogu reci",
        ),
    ),
    (
        "lock",
        "",
        (
            "lock",
            "lock everything",
            "panic",
            "zakljucaj",
            "blokiraj",
        ),
    ),
    (
        "click",
        "",
        (
            "click",
            "click here",
            "left click",
            "klik",
            "klikni",
            "klikni ovdje",
        ),
    ),
    (
        "key",
        "tab",
        ("tab", "next", "next item", "press tab", "sljedece", "sledece", "dalje"),
    ),
    (
        "key",
        "shift+tab",
        (
            "back tab",
            "previous",
            "previous item",
            "shift tab",
            "nazad",
            "prethodno",
            "prethodni",
            "natrag",
        ),
    ),
    (
        "key",
        "enter",
        ("enter", "press enter", "return", "potvrdi", "unesi"),
    ),
    (
        "key",
        "space",
        ("space", "press space", "razmak"),
    ),
    (
        "key",
        "esc",
        ("escape", "cancel", "close", "otkazi", "zatvori"),
    ),
    (
        "scroll",
        "up",
        ("scroll up", "skrolaj gore", "pomjeri gore", "pomakni gore"),
    ),
    (
        "scroll",
        "down",
        ("scroll down", "skrolaj dolje", "skrolaj dole", "pomjeri dolje", "pomakni dolje"),
    ),
)

_TYPE_PREFIXES = ("type ", "napisi ", "ukucaj ", "tipkaj ", "unesi tekst ")
_OPEN_PREFIXES = ("open ", "launch ", "start ", "go to ", "otvori ", "pokreni ", "startuj ")


def parse_command(text: str, custom: Optional[dict] = None) -> VoiceIntent:
    """Turn a spoken sentence into one intent. Never raises.

    ``custom`` maps a phrase the user added to the text it should type; it is
    checked after the built-in commands, so it can never shadow "stop".
    """
    raw = (text or "").strip()
    working = _strip_fillers(raw)
    cleaned = _norm(working)
    if not cleaned:
        return VoiceIntent("unknown")

    for action, argument, phrases in _MATCHES:
        if cleaned in phrases:
            return VoiceIntent(action, argument)

    for prefix in _TYPE_PREFIXES:
        if cleaned.startswith(prefix):
            # Slice the original-case text so "type Hello World" keeps its capitals.
            return VoiceIntent("type", working[len(prefix) :].strip())
    for prefix in _OPEN_PREFIXES:
        if cleaned.startswith(prefix):
            return VoiceIntent("open_app", _norm(working[len(prefix) :]))

    lookup = {
        _norm(str(k)): str(v)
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
        import faster_whisper  # noqa: F401

        found.append("faster-whisper")
    except Exception:
        pass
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


def _recognize_whisper_cpp(wav: str, language: Optional[str] = None) -> Tuple[str, str]:
    exe = whisper_cpp_exe()
    if not exe:
        return "", "whisper.cpp binary not found"
    models = Path(__file__).resolve().parents[2] / "models"
    # The multilingual checkpoint understands Bosnian/Croatian/Serbian;
    # the English-only one is only a last resort.
    candidates = [models / "ggml-base.bin", models / "ggml-small.bin", models / "ggml-base.en.bin"]
    model = next((path for path in candidates if path.exists()), None)
    if model is None:
        return "", (
            "whisper.cpp needs a multilingual model file, for example "
            f"{models / 'ggml-base.bin'}"
        )
    cmd = [exe, "-m", str(model), "-f", wav, "-nt"]
    if language and language != "auto":
        cmd += ["-l", str(language)]
    code, out = _run(cmd)
    if code != 0:
        return "", out.strip() or "whisper.cpp failed"
    return out.strip(), ""


_FASTER_MODEL = None
_FASTER_MODEL_NAME = ""
_FASTER_LOCK = threading.Lock()


def _recognize_faster_whisper(wav: str, language: Optional[str] = None) -> Tuple[str, str]:
    """Transcribe with faster-whisper (CTranslate2); downloads a model once.

    ``base`` is the default because it is small enough to run on a normal
    laptop, and multilingual checkpoints understand Bosnian/Croatian/Serbian.
    """
    global _FASTER_MODEL, _FASTER_MODEL_NAME
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception:
        return "", "faster-whisper not installed"

    model_name = "base"
    try:
        with _FASTER_LOCK:
            if _FASTER_MODEL is None or _FASTER_MODEL_NAME != model_name:
                _FASTER_MODEL = WhisperModel(model_name, device="cpu", compute_type="int8")
                _FASTER_MODEL_NAME = model_name
            model = _FASTER_MODEL
        segments, _info = model.transcribe(
            wav,
            language=language if language and language != "auto" else None,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        text = " ".join(str(segment.text).strip() for segment in segments).strip()
        return text, ""
    except Exception as exc:
        return "", str(exc)


def _recognize_openai_whisper(wav: str, language: Optional[str] = None) -> Tuple[str, str]:
    try:
        import whisper  # type: ignore
    except Exception:
        return "", "openai-whisper not installed"
    try:
        model = whisper.load_model("base")
        kwargs = {}
        if language and language != "auto":
            kwargs["language"] = language
        result = model.transcribe(wav, **kwargs)
        return str(result.get("text", "")).strip(), ""
    except Exception as exc:
        return "", str(exc)


def recognize_file(wav_path: str, language: Optional[str] = None) -> Tuple[str, str]:
    """Return (text, error) from the best local engine available."""
    path = Path(wav_path)
    if not path.exists():
        return "", "No recording found."
    errors: list[str] = []
    for name, fn in (
        ("faster-whisper", lambda w: _recognize_faster_whisper(w, language)),
        ("openai-whisper", lambda w: _recognize_openai_whisper(w, language)),
        ("whisper.cpp", lambda w: _recognize_whisper_cpp(w, language)),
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
        "\"keyboard\", \"scan\", \"stop\". Na bosnkom: \"otvori <program>\", \"citaj\", "
        "\"klikni\", \"skrolaj dolje\", \"nazad\", \"unesi\", \"tastatura\", \"skeniraj\", \"stani\"."
    )


# The BCS command keypad: same helpers, labelled the way the user speaks.
BCS_VOICE_KEYPAD: tuple[tuple[str, str], ...] = (
    ("Čitaj kopirano", "čitaj"),
    ("Klikni", "klikni"),
    ("Tab", "tab"),
    ("Prethodno", "nazad"),
    ("Enter", "enter"),
    ("Razmak", "razmak"),
    ("Escape", "escape"),
    ("Skroluj gore", "skrolaj gore"),
    ("Skroluj dole", "skrolaj dolje"),
    ("Velika tastatura", "tastatura"),
    ("Skeniranje", "skeniraj"),
    ("Uputstvo", "pomoć"),
    ("Zaključaj (dva puta)", "zaključaj"),
    ("Zaustavi sve", "zaustavi sve"),
)


def voice_keypad(language: str = "English") -> tuple[tuple[str, str], ...]:
    """The command buttons for the chosen language."""
    from sidro.core.bcs import is_bcs

    return BCS_VOICE_KEYPAD if is_bcs(language) else VOICE_KEYPAD
