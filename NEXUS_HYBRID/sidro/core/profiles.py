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
    "reduce_motion": False,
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
    "voice_auto_stop": True,
    "voice_language": "auto",
    "voice_model": "base",
    "gaze_port": 8777,
    # A local program must present the token before the bridge moves the pointer.
    "gaze_require_token": True,
    # --- language for phrases, voice and OCR ------------------------------
    "language": "English",
    # The sidebar/menu translation is a separate switch, off by default.
    "bcs_interface": False,
    # --- built-in webcam head tracker -------------------------------------
    # A webcam sees the user mirrored, so a head movement to the user's right
    # moves the face to the LEFT of the raw frame. "invert_x" puts the pointer
    # back under the movement; a driver that already mirrors the picture can
    # turn it off.
    "camera_index": 0,
    "camera_invert_x": True,
    "camera_invert_y": False,
    "camera_gain": 2.5,
    "camera_smoothing": 0.30,
    "camera_dead_zone": 0.02,
    # Starting the camera also turns Click for me on, so a held head position clicks.
    "camera_click_dwell": True,
    # Persisted so a restart reuses the saved centre instead of asking again.
    "camera_neutral_x": None,
    "camera_neutral_y": None,
    "dwell_gesture": "left click",
    "sound_cues": True,
    # --- spoken interface for blind users --------------------------------
    "self_voice": True,
    "speak_focus": True,
    "autostart": False,
    "minimize_to_tray": False,
    "custom_phrases": {},
    "favourites": [],
}

# Values a new profile must never wipe: they belong to the person, not to a
# visual/reading profile.
PROFILE_SAFE_KEYS = (
    "custom_phrases",
    "favourites",
    "global_shortcuts",
    "autostart",
    "minimize_to_tray",
    "self_voice",
    "speak_focus",
    "language",
    "bcs_interface",
    "camera_index",
    "camera_invert_x",
    "camera_invert_y",
    "camera_gain",
    "camera_smoothing",
    "camera_dead_zone",
    "camera_click_dwell",
    "camera_neutral_x",
    "camera_neutral_y",
    "dwell_seconds",
    "dwell_jitter",
    "gaze_port",
    "gaze_require_token",
    "dry_run",
)

PROFILES = {
    "Custom / combined": {},
    "Hands-free / limited mobility": {"large_text": True, "low_stimulation": True},
    "Blind / low vision": {"large_text": True, "high_contrast": True, "speech_rate": 165},
    "Low vision / reading support": {"large_text": True, "high_contrast": False, "speech_rate": 160},
    "Dyslexia / reading support": {"dyslexic_font": True, "large_text": True, "low_stimulation": True},
    "Deaf / hard of hearing": {"large_text": True, "high_contrast": True},
    "Low stimulation / seizure-aware": {"low_stimulation": True, "high_contrast": False, "reduce_motion": True},
    "Cognitive / learning support": {"large_text": True, "low_stimulation": True, "reduce_motion": True},
    "BCS / Bosnian-Croatian-Serbian": {
        "language": "Bosnian / Croatian / Serbian (BCS)",
        "speech_rate": 160,
    },
}


def settings_path() -> Path:
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    elif system == "Darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "SIDRO" / "settings.json"


class ProfileStore:
    def __init__(self) -> None:
        self.path = settings_path()
        self.data: Dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        # One-time migration from the old "NEXUS HYBRID" settings folder.
        if not self.path.exists():
            for old_name in ("NEXUS_HYBRID", "NEXUS HYBRID"):
                old_path = self.path.parent.parent / old_name / "settings.json"
                if old_path.is_file():
                    try:
                        self.path.parent.mkdir(parents=True, exist_ok=True)
                        self.path.write_text(old_path.read_text(encoding="utf-8"), encoding="utf-8")
                    except Exception:
                        pass
                    break
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                # Keep unknown keys too: a newer version may have saved a
                # setting the old schema does not know about yet, and silently
                # dropping it is exactly how camera calibration disappeared.
                for k, v in raw.items():
                    self.data[k] = v
        except Exception:
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")

    def apply_profile(self, name: str) -> None:
        keep = {key: self.data.get(key) for key in PROFILE_SAFE_KEYS if key in self.data}
        self.data = dict(DEFAULTS)
        self.data.update(keep)  # a profile changes comfort, not the person's own data
        self.data.update(PROFILES.get(name, {}))  # the profile's own choices win
        self.data["profile"] = name
        self.save()
