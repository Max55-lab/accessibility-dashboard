from __future__ import annotations
import json
import os
import platform
from pathlib import Path
from typing import Any, Dict

DEFAULTS: Dict[str, Any] = {
    "profile": "Custom / combined",
    "large_text": False,
    "high_contrast": False,
    "low_stimulation": False,
    "dyslexic_font": False,
    "speech_rate": 170,
    "dry_run": False,
    "always_on_top": False,
    "dwell_seconds": 1.2,
    "dwell_jitter": 20,
    "scan_interval_ms": 1400,
    "scan_columns": 3,
    "keyboard_font_pt": 26,
    "global_shortcuts": True,
    "os_guide": "Automatic",
    "voice_seconds": 6,
    "gaze_port": 8777,
    "dwell_gesture": "left click",
    "sound_cues": True,
    "custom_phrases": {},
    "favourites": [],
}

PROFILES = {
    "Custom / combined": {},
    "Hands-free / limited mobility": {"large_text": True, "low_stimulation": True},
    "Blind / low vision": {"large_text": True, "high_contrast": True, "speech_rate": 165},
    "Low vision / reading support": {"large_text": True, "high_contrast": False, "speech_rate": 160},
    "Dyslexia / reading support": {"dyslexic_font": True, "large_text": True, "low_stimulation": True},
    "Deaf / hard of hearing": {"large_text": True, "high_contrast": True},
    "Low stimulation / seizure-aware": {"low_stimulation": True, "high_contrast": False, "reduce_motion": True},
    "Cognitive / learning support": {"large_text": True, "low_stimulation": True, "reduce_motion": True},
}


def settings_path() -> Path:
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    elif system == "Darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "NEXUS_HYBRID" / "settings.json"


class ProfileStore:
    def __init__(self) -> None:
        self.path = settings_path()
        self.data: Dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k in DEFAULTS:
                        self.data[k] = v
        except Exception:
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")

    def apply_profile(self, name: str) -> None:
        self.data = dict(DEFAULTS)
        self.data["profile"] = name
        self.data.update(PROFILES.get(name, {}))
        self.save()
