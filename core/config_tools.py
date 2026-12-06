"""Validation and import/export for ``config.json``.

A malformed hand-edited config should produce a readable list of problems
instead of a half-broken application.  Validation is intentionally lightweight
(type checks and cross-field checks) and has no third-party dependencies.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

KNOWN_MODULES = {
    "eye", "voice", "reader", "switch", "app_bridge", "app_control",
}

#: Numeric module settings that are cast with ``int()``/``float()`` while the
#: GUI and services are built.  A hand-edited string here used to raise before
#: the window appeared, so it must be rejected by ``validate_config`` instead.
NUMERIC_MODULE_SETTINGS: Dict[str, tuple[str, ...]] = {
    "eye": (
        "camera_index", "width", "height", "fps", "sensitivity", "smoothing",
        "blink_threshold", "dwell_ms", "dwell_radius", "gesture_cooldown_ms",
        "drift_edge_seconds", "rest_after_minutes", "rest_duration_s",
    ),
    "voice": ("samplerate", "blocksize", "min_confidence", "wake_timeout_s"),
    "reader": ("rate", "volume", "poll_ms"),
    "switch": ("scan_interval_ms", "max_targets"),
    "app_control": ("max_targets", "search_limit", "ocr_min_confidence"),
}


def _is_number(value: Any) -> bool:
    """True for real JSON numbers, but not for booleans (``bool`` is an int)."""

    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_number(
    problems: List[str],
    key: str,
    value: Any,
    *,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
    integer: bool = False,
) -> None:
    if not _is_number(value) or not math.isfinite(float(value)):
        problems.append(f"'{key}' must be a number")
        return
    number = float(value)
    if integer and not number.is_integer():
        problems.append(f"'{key}' must be a whole number")
        return
    if minimum is not None and number < minimum:
        problems.append(f"'{key}' must be at least {minimum:g}")
    if maximum is not None and number > maximum:
        problems.append(f"'{key}' must be at most {maximum:g}")


def validate_config(config: Dict[str, Any]) -> List[str]:
    """Return human-readable problems; an empty list means the config is OK."""

    problems: List[str] = []
    if not isinstance(config, dict):
        return ["Root configuration must be a JSON object"]

    for section in ("general", "hotkeys", "modules", "routines"):
        if section in config and not isinstance(config[section], dict):
            problems.append(f"'{section}' must be an object")

    hotkeys = config.get("hotkeys", {})
    if isinstance(hotkeys, dict):
        from core.hotkey_manager import normalize_hotkey

        seen: Dict[frozenset[str], str] = {}
        for action, spec in hotkeys.items():
            if not isinstance(spec, str) or not spec.strip():
                continue
            try:
                combo = normalize_hotkey(spec)
            except ValueError as exc:
                problems.append(f"hotkey '{action}': {exc}")
                continue
            if combo in seen:
                problems.append(f"hotkey conflict: '{action}' duplicates '{seen[combo]}'")
            else:
                seen[combo] = action

    modules = config.get("modules", {})
    if isinstance(modules, dict):
        for module_id, settings in modules.items():
            if module_id not in KNOWN_MODULES:
                problems.append(f"unknown module '{module_id}' (external plugins may still use it)")
            if not isinstance(settings, dict):
                problems.append(f"module '{module_id}' settings must be an object")
                continue
            for key in NUMERIC_MODULE_SETTINGS.get(module_id, ()):
                if key in settings:
                    _check_number(problems, key, settings[key])
            if module_id == "voice" and "min_confidence" in settings:
                value = settings["min_confidence"]
                if _is_number(value) and not 0.0 <= float(value) <= 1.0:
                    problems.append("'min_confidence' must be between 0 and 1")
            if module_id == "reader" and "volume" in settings:
                value = settings["volume"]
                if _is_number(value) and not 0.0 <= float(value) <= 1.0:
                    problems.append("'volume' must be between 0 and 1")

    general = config.get("general", {})
    if isinstance(general, dict):
        timeout = general.get("idle_timeout_s", 300)
        if not _is_number(timeout) or not math.isfinite(float(timeout)) or float(timeout) < 5:
            problems.append("'idle_timeout_s' must be at least 5 seconds")
        for key in (
            "face_profiles_enabled",
            "face_recognize_on_start",
            "face_confirm_on_start",
            "high_contrast",
            "reduced_motion",
        ):
            if key in general and not isinstance(general[key], bool):
                problems.append(f"'{key}' must be true or false")
        if "face_match_threshold" in general:
            value = general["face_match_threshold"]
            if (
                not _is_number(value)
                or not math.isfinite(float(value))
                or not 0.80 <= float(value) <= 0.999
            ):
                problems.append("'face_match_threshold' must be between 0.80 and 0.999")
        if "face_samples" in general:
            value = general["face_samples"]
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 15:
                problems.append("'face_samples' must be between 1 and 15")
        # Cast during startup before the GUI exists; a string would crash.
        for key in ("input_cooldown_ms", "ui_scale_percent"):
            if key in general:
                _check_number(problems, key, general[key])

    routines = config.get("routines", {})
    if isinstance(routines, dict) and "check_interval_s" in routines:
        _check_number(
            problems, "check_interval_s", routines["check_interval_s"], minimum=1
        )

    return problems


def load_config_file(path: str | Path) -> Dict[str, Any]:
    """Read a JSON config file with a clear error on failure."""

    path = Path(path).expanduser()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object")
    return data


def export_config(path: str | Path, config: Dict[str, Any]) -> None:
    """Atomically write a config to ``path`` (shareable backup)."""

    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


def import_config(path: str | Path) -> Dict[str, Any]:
    """Load and validate a config; raises ``ValueError`` with all problems."""

    config = load_config_file(path)
    problems = validate_config(config)
    if problems:
        raise ValueError("; ".join(problems))
    return config


# ----------------------------------------------------------------------
# Profile bundle (UC-10): settings + local profiles in one shareable file.
# ----------------------------------------------------------------------
def export_bundle(
    path: str | Path,
    config: Dict[str, Any],
    profiles: Dict[str, Any] | None = None,
    users: Dict[str, Any] | None = None,
) -> None:
    """Package configuration, per-app and per-person profiles into one file."""

    bundle = {
        "format": "accessibility-dashboard-bundle",
        "version": 2,
        "config": config,
        "profiles": profiles or {},
        "users": users or {},
    }
    export_config(path, bundle)


def import_bundle(path: str | Path) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Read a bundle; raises ``ValueError`` when its config is invalid."""

    data = load_config_file(path)
    if data.get("format") != "accessibility-dashboard-bundle":
        raise ValueError("This file is not an Accessibility Dashboard profile bundle")
    config = data.get("config")
    if not isinstance(config, dict):
        raise ValueError("Bundle is missing its 'config' object")
    problems = validate_config(config)
    if problems:
        raise ValueError("; ".join(problems))
    profiles = data.get("profiles", {})
    if not isinstance(profiles, dict):
        raise ValueError("Bundle 'profiles' must be an object")
    return config, profiles


def read_bundle_users(path: str | Path) -> Dict[str, Any]:
    """Per-person profiles from a bundle; older v1 bundles simply return {}."""

    data = load_config_file(path)
    if data.get("format") != "accessibility-dashboard-bundle":
        raise ValueError("This file is not an Accessibility Dashboard profile bundle")
    users = data.get("users", {})
    return users if isinstance(users, dict) else {}
