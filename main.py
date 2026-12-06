#!/usr/bin/env python3
"""Accessibility Dashboard -- unified hub for modular assistive technology.

Usage:
    python main.py                     # uses ./config.json
    python main.py --config my.json    # custom configuration

The startup sequence deliberately keeps dependencies optional:
    1. load JSON config (created with sane defaults if missing)
    2. create the framework-agnostic event bus
    3. discover adapters through modules.registry (built-ins + entry points)
    4. create hotkey manager
    5. build the Qt window and bridge bus events onto the GUI thread
    6. restore modules the user left enabled
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.event_bus import EventBus  # noqa: E402
from core.hotkey_manager import HotkeyManager  # noqa: E402
from core.module_manager import ModuleManager  # noqa: E402
from modules.registry import factories_from_specs, discover_specs  # noqa: E402

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

DEFAULT_CONFIG: Dict[str, Any] = {
    "general": {
        # Opt-in only: the user must save this setting before an OS entry is written.
        "auto_start_enabled": False,
        "start_modules_on_launch": True,
        "minimize_to_tray": False,
        "language": "bs-BA",
        "idle_timeout_s": 300,
        "onboarding_done": False,
        "confirm_destructive": True,
        "dry_run": False,
        "verify_actions": True,
        "ui_scale_percent": 100,
        "font_family": "",
        "high_contrast": False,
        "reduced_motion": False,
        "pause_heavy_on_idle": False,
        "consent_camera": False,
        "consent_microphone": False,
        # Both switches must be true before the camera is opened for faces.
        "face_profiles_enabled": False,
        "face_recognize_on_start": False,
        "face_confirm_on_start": True,
        "face_match_threshold": 0.95,
        "face_samples": 5,
        "allowlist": [],
        "blocklist": [],
        "supervised": False,
        "input_cooldown_ms": 250,
    },
    "hotkeys": {
        "toggle:eye": "alt+e",
        "toggle:voice": "alt+v",
        "toggle:reader": "alt+r",
        "toggle:switch": "alt+s",
        "toggle:app_bridge": "alt+a",
        "toggle:app_control": "alt+shift+a",
        "calibrate": "alt+c",
        "stop_all": "alt+shift+q",
        "emergency_stop": "alt+shift+x",
        "undo": "alt+z",
        "read_screen": "alt+shift+r",
        "settings": "ctrl+,",
        "task_record": "alt+shift+t",
        "help": "alt+h",
        "demo": "alt+shift+d",
        "focus_mode": "alt+shift+f",
        "rest_eyes": "alt+shift+e",
        "fill_form": "alt+shift+i",
        "profile_save": "alt+shift+p",
        "user_next": "alt+shift+k",
        "speech_cycle": "alt+shift+v",
        "routine_run": "alt+shift+u",
    },
    "modules": {
        "eye": {
            "enabled": False,
            "camera_index": 0,
            "width": 640,
            "height": 480,
            "fps": 30,
            "sensitivity": 1.6,
            "smoothing": 1.0,
            "blink_threshold": 0.22,
            "model_path": "",
            "click_mode": "dwell",
            "dwell_ms": 900,
            "dwell_radius": 0.055,
            "cursor_enabled": True,
            "preview": True,
            "monitor_mode": "primary",
            "gesture_actions": False,
            "gesture_cooldown_ms": 2000,
            "auto_recalibrate": True,
            "drift_edge_seconds": 6.0,
            "rest_after_minutes": 20.0,
            "rest_duration_s": 20.0,
            "cross_modal_confirm": True,
            "direction_actions": {
                "left": "none",
                "right": "none",
                "up": "scroll_up",
                "down": "scroll_down",
                "centre": "none",
            },
            "calibration": None,
        },
        "voice": {
            "enabled": False,
            "model_path": "",
            "language": "en-US",
            "device_index": None,
            "samplerate": 16000,
            "blocksize": 8000,
            "use_grammar": False,
            "dynamic_grammar": True,
            "adaptive_confidence": False,
            "min_confidence": 0.45,
            "commands": None,
            "wake_word": False,
            "wake_phrases": ["hey dashboard", "hello dashboard"],
            "wake_timeout_s": 6.0,
        },
        "reader": {
            "enabled": False,
            "backend": "auto",
            "tts_enabled": True,
            "rate": 170,
            "volume": 1.0,
            "read_focus_on_change": True,
            "read_hovered": True,
            "poll_ms": 700,
            "braille_enabled": False,
            "speech_delegate": "auto",
            "nvda_dll": "",
            "critical_local_fallback": True,
        },
        "switch": {
            "enabled": False,
            "scan_interval_ms": 900,
            "switch_key": "space",
            "wrap": True,
            "speak_labels": True,
            "pause_on_select": False,
            "max_targets": 60,
            "switch_source": "key",
            "cross_modal_confirm": True,
        },
        "app_bridge": {
            "enabled": False,
            "scan_on_start": True,
            "cache_path": "assets/apps.json",
            "auto_focus_after_launch": True,
        },
        "app_control": {
            "enabled": False,
            "max_targets": 8,
            "search_limit": 200,
            "auto_refresh_on_focus": True,
            "ocr_enabled": False,
            "ocr_languages": "bos+hrv+srp_latn+eng",
            "ocr_min_confidence": 30,
        },
    },
    # Local-only automations.  Definitions live in assets/routines.json; these
    # two settings only control the background trigger loop.
    "routines": {
        "enabled": True,
        "check_interval_s": 10,
    },
}


def load_config(path: Path) -> Dict[str, Any]:
    """Load JSON config, merge over defaults, validate, keep last-known-good.

    Spec: invalid configuration is validated and **not half-applied**; we try
    the ``.bak`` copy, then fall back to safe defaults, and report problems
    rather than silently accepting unsafe values.
    """

    from core.config_tools import validate_config

    defaults = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy

    def _apply(user_config: Dict[str, Any]) -> Dict[str, Any]:
        merged = json.loads(json.dumps(defaults))
        for section, values in user_config.items():
            if isinstance(values, dict) and isinstance(merged.get(section), dict):
                merged[section].update(values)
            else:
                merged[section] = values
        return merged

    backup = path.with_suffix(path.suffix + ".bak")
    for candidate in (path, backup):
        if not candidate.exists():
            continue
        try:
            # ``utf-8-sig`` tolerates a BOM added by Notepad/other editors.
            user_config = json.loads(candidate.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            print(f"Warning: ignoring invalid config {candidate}: {exc}", file=sys.stderr)
            continue
        if not isinstance(user_config, dict):
            print(f"Warning: ignoring invalid config {candidate}: top level must be an object", file=sys.stderr)
            continue
        merged = _apply(user_config)
        problems = validate_config(merged)
        if problems:
            print(f"Warning: config {candidate} has issues:", file=sys.stderr)
            for problem in problems:
                print(f"  - {problem}", file=sys.stderr)
            if candidate == backup:
                return defaults
            continue  # try last-known-good backup, else defaults
        return merged
    return defaults


def main() -> int:
    parser = argparse.ArgumentParser(description="Accessibility Dashboard")
    parser.add_argument("--config", type=Path, default=ROOT / "config.json", help="Path to config.json")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format=LOG_FORMAT,
        filename=ROOT / "accessibility_dashboard.log",
        filemode="a",
    )
    config = load_config(args.config)
    bus = EventBus()

    # --- cross-cutting services shared by every adapter and panel --------
    # They are registered before ModuleManager builds the adapters, so
    # AppControl can find the same history/executor the GUI displays.
    from core.action_executor import ActionExecutor
    from core.action_history import ActionHistory
    from core.audit_log import AuditLog
    from core.dynamic_help import DynamicHelp
    from core.form_filler import FormFiller
    from core.gaze_keyboard import GazeKeyboard
    from core.idle_monitor import IdleMonitor
    from core.metrics import Metrics
    from core.ocr import OcrEngine
    from core.privacy import PrivacyManager
    from core.routines import RoutineManager
    from core.safety import SafetyGuard
    from core.services import SERVICES
    from core.simulation import SimulationMode
    from core.task_recorder import TaskRecorder
    from core.voice_adaptation import VoiceAdaptation
    from core.adaptive import AdaptiveEngine, CapabilityRegistry

    general = config.get("general", {})
    capability_registry = CapabilityRegistry(bus)
    capability_registry.seed_platform_baseline()
    adaptive_engine = AdaptiveEngine(bus, capability_registry)
    history = ActionHistory(bus)
    safety = SafetyGuard(bus, general)
    executor = ActionExecutor(
        bus,
        history,
        safety,
        {
            "confirm_destructive": general.get("confirm_destructive", True),
            "verify_actions": general.get("verify_actions", True),
            "dry_run": general.get("dry_run", False),
            "input_cooldown_ms": general.get("input_cooldown_ms", 250),
        },
    )
    metrics = Metrics(bus)
    idle = IdleMonitor(bus, float(general.get("idle_timeout_s", 300)))
    # --- extended local-only services (recordings, privacy, help, demo) ------
    audit = AuditLog(bus)
    recorder = TaskRecorder(bus)
    privacy = PrivacyManager(bus, config)

    # Keep sensor capability state truthful without opening either sensor.
    # Consent grants permission to request/start a feature; it does not prove
    # that a device is connected or operational.
    def sync_privacy_capabilities(topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        consents = payload.get("consents", {})
        active = payload.get("active", {})
        for kind, capability_id in (("camera", "camera.capture"), ("microphone", "microphone.capture")):
            granted = bool(consents.get(kind, False))
            is_active = bool(active.get(kind, False))
            state = "available" if is_active else "not_tested" if granted else "permission_required"
            capability_registry.update(
                capability_id,
                state=state,
                permission_granted=granted,
                limitations=[] if is_active else ["Device has not been started and validated in this session."],
            )

    privacy_state_subscription = bus.subscribe("privacy.state", sync_privacy_capabilities)
    sync_privacy_capabilities("privacy.state", {
        "consents": privacy.consents,
        "active": privacy.active,
    })

    def sync_sensor_indicator(topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        kind = str(payload.get("kind", ""))
        capability_id = {"camera": "camera.capture", "microphone": "microphone.capture"}.get(kind)
        if not capability_id:
            return
        active = bool(payload.get("active", False))
        granted = bool(privacy.consents.get(kind, False))
        state = "available" if active else ("not_tested" if granted else "permission_required")
        capability_registry.update(
            capability_id,
            state=state,
            permission_granted=granted,
            limitations=[] if active else (["Permission is required."] if not granted else ["Sensor is not currently active."]),
        )

    sensor_indicator_subscription = bus.subscribe("privacy.indicator", sync_sensor_indicator)
    help_service = DynamicHelp(bus)
    form_filler = FormFiller(bus)
    gaze_keyboard = GazeKeyboard(bus)
    voice_adaptation = VoiceAdaptation(bus)
    voice_adaptation.threshold = float(
        config.get("modules", {}).get("voice", {}).get("min_confidence", 0.45)
    )
    simulation = SimulationMode(bus)
    # Per-person snapshots complement per-application context profiles on a
    # shared computer.  No module is auto-started when a person is selected.
    from core.user_profiles import UserProfiles

    user_profiles = UserProfiles(bus)
    # Optional offline face signatures only *select* one of those profiles.
    # The camera stays closed unless both consent and the feature are enabled.
    from core.face_profiles import FaceProfiles

    face_profiles = FaceProfiles(bus, config)
    # Local OCR is shared with App Controls and configured from its settings.
    app_control_cfg = config.get("modules", {}).get("app_control", {})
    ocr = OcrEngine(
        bus,
        languages=app_control_cfg.get("ocr_languages", ""),
        min_confidence=float(app_control_cfg.get("ocr_min_confidence", 30)),
    )
    # Routines are user recipes stored on disk; the timer only handles "time"
    # triggers and is harmless when no routine uses one.
    routines_cfg = config.get("routines", {})
    routines = RoutineManager(
        bus, check_interval_s=float(routines_cfg.get("check_interval_s", 10))
    )
    if routines_cfg.get("enabled", True):
        routines.start()
    from modules.voice_control.commands import BUILTIN_COMMANDS

    help_service.update_commands(BUILTIN_COMMANDS)
    services = {
        "action_history": history,
        "safety_guard": safety,
        "action_executor": executor,
        "metrics": metrics,
        "idle_monitor": idle,
        "audit_log": audit,
        "task_recorder": recorder,
        "privacy": privacy,
        "help": help_service,
        "form_filler": form_filler,
        "gaze_keyboard": gaze_keyboard,
        "voice_adaptation": voice_adaptation,
        "simulation": simulation,
        "ocr": ocr,
        "routines": routines,
        "user_profiles": user_profiles,
        "face_profiles": face_profiles,
        "capabilities": capability_registry,
        "adaptive_engine": adaptive_engine,
    }
    for name, service in services.items():
        SERVICES.register(name, service)
    # Selecting another person is an action too: Alt+Z brings the previous
    # profile back.  The guard flag prevents the undo from pushing a new entry.
    undoing_profile = False

    def remember_profile_switch(topic: str, payload: Any) -> None:
        nonlocal undoing_profile
        if undoing_profile or not isinstance(payload, dict):
            return
        target = str(payload.get("name", "")).strip()
        active = user_profiles.users.get(user_profiles.active, {})
        previous = str(active.get("name") or user_profiles.active or "")
        if not previous or previous.casefold() == target.casefold():
            return

        def undo() -> None:
            nonlocal undoing_profile
            undoing_profile = True
            try:
                bus.publish("user.switch", {"name": previous})
            finally:
                undoing_profile = False

        history.push(
            f"Profile: {target}", module="user_profiles", kind="profile", undo=undo,
            action="user.switch",
        )

    profile_subscription = bus.subscribe("user.switch", remember_profile_switch)
    # Undo/redo belong to the shared history, not to any single adapter, so
    # they must keep working even when App Controls (or every module) is off.
    undo_subscriptions = (
        bus.subscribe("ui.undo", lambda topic, payload: history.undo()),
        bus.subscribe("ui.redo", lambda topic, payload: history.redo()),
        profile_subscription,
    )
    idle.start()

    def install_excepthook() -> None:
        def hook(exc_type: Any, exc: BaseException, tb: Any) -> None:
            logging.getLogger("dashboard").error("Unhandled exception", exc_info=(exc_type, exc, tb))
            bus.error("Dashboard", f"Unexpected error: {exc}", exc)

        sys.excepthook = hook

    install_excepthook()

    try:
        from PyQt6.QtWidgets import QApplication
    except Exception as exc:
        print(
            "PyQt6 is required for the dashboard GUI. Install it with:\n"
            "    pip install -r requirements.txt\n"
            f"Import error: {exc}",
            file=sys.stderr,
        )
        return 1

    app = QApplication(sys.argv)
    app.setApplicationName("Accessibility Dashboard")
    app.setOrganizationName("AccessibilityDashboard")

    # --- modular bridge: discover adapters without importing them directly ---
    specs = discover_specs()
    factories = factories_from_specs(specs)

    def config_for(module_id: str) -> Dict[str, Any]:
        return config.setdefault("modules", {}).setdefault(module_id, {})

    ModuleManager.config_for = staticmethod(config_for)
    manager = ModuleManager(bus, factories)
    # Modules are also discoverable through the service registry so Switch can
    # reuse App Controls' progressive-disclosure target list without importing it.
    for module_id, module_instance in manager.modules.items():
        SERVICES.register(module_id, module_instance)
    SERVICES.register("modules", manager.modules)

    def sync_module_capability_failure(topic: str, payload: Any) -> None:
        if not isinstance(payload, dict) or payload.get("state") != "error":
            return
        mapping = {"eye": ("camera.capture", "camera"), "voice": ("microphone.capture", "microphone")}
        item = mapping.get(str(payload.get("module", "")))
        if not item:
            return
        capability_id, kind = item
        granted = bool(privacy.consents.get(kind, False))
        capability_registry.update(
            capability_id,
            state="unavailable" if granted else "permission_required",
            permission_granted=granted,
            limitations=[str(payload.get("message") or "The module could not start.")],
        )

    module_capability_subscription = bus.subscribe("module.status", sync_module_capability_failure)

    # Probe the platform accessibility bridge after QApplication exists. This
    # does not request permissions and does not start screen capture.
    try:
        from modules.screen_reader.backends import create_backend
        native_backend = create_backend("auto")
        native_ok, native_message = native_backend.availability()
        native_name = str(getattr(native_backend, "name", "unknown"))
        if native_name == "qt":
            fallback_reason = str(getattr(native_backend, "fallback_reason", "") or native_message)
            capability_registry.update(
                "accessibility.tree",
                state="degraded",
                requires_permission=False,
                permission_granted=None,
                details={"backend": "qt", "message": fallback_reason},
                limitations=["Only NEXUS's own Qt interface is available; cross-application accessibility is not verified.", fallback_reason],
            )
        else:
            native_state = "available" if native_ok else (
                "permission_required" if "permission" in native_message.casefold() or "grant" in native_message.casefold() else "unavailable"
            )
            capability_registry.update(
                "accessibility.tree",
                state=native_state,
                requires_permission=native_name == "ax",
                permission_granted=native_ok if native_name == "ax" else None,
                details={"backend": native_name, "message": native_message},
                limitations=[] if native_ok else [native_message],
            )
    except Exception as exc:
        capability_registry.update(
            "accessibility.tree",
            state="unavailable",
            details={"message": str(exc)},
            limitations=["Native accessibility backend could not be initialized."],
        )

    # Context profiles apply saved per-application settings on window changes.
    from core.context_profiles import ContextProfiles

    profiles = ContextProfiles(bus)
    SERVICES.register("context_profiles", profiles)

    # Voice commands and the global "cycle voice" hotkey both arrive on the bus;
    # config.json lives here, so this is the single place that persists them.
    from core.external_speech import apply_delegate

    def on_delegate_request(topic: str, payload: Any) -> None:
        value = payload.get("delegate", "") if isinstance(payload, dict) else payload
        if not apply_delegate(bus, config, value):
            bus.warning("Speech bridge", f"Unknown speech mode: {value}")

    def announce_speech_status(topic: str, payload: Any) -> None:
        reader = manager.get("reader")
        status = (
            reader.speech_status()
            if reader is not None and hasattr(reader, "speech_status")
            else {"backend": "local", "external": False}
        )
        if status.get("external"):
            text = f"Govorni most: {status.get('backend')}. Obavještenja idu ka spoljašnjem čitaču."
        else:
            text = "Govorni most: lokalni glas."
        bus.publish("reader.say", {"text": text})

    speech_subscriptions = (
        bus.subscribe("speech.delegate", on_delegate_request),
        bus.subscribe("speech.status.request", announce_speech_status),
    )

    # Optional power saving: pause continuous webcam + speech inference after a
    # period of inactivity, then restore only what we paused ourselves.
    auto_paused: set[str] = set()

    def pause_heavy(topic: str, payload: Any) -> None:
        if not config.get("general", {}).get("pause_heavy_on_idle", False):
            return
        for module_id in ("eye", "voice"):
            module = manager.get(module_id)
            if module is not None and module.is_running:
                manager.stop_module(module_id)
                auto_paused.add(module_id)

    def resume_heavy(topic: str, payload: Any) -> None:
        if not auto_paused:
            return
        for module_id in list(auto_paused):
            manager.start_module(module_id)
        auto_paused.clear()

    idle_subscriptions = (
        bus.subscribe("system.idle", pause_heavy),
        bus.subscribe("system.active", resume_heavy),
    )
    def register_hotloaded(topic: str, payload: Any) -> None:
        for module_id in payload.get("added", []) if isinstance(payload, dict) else ():
            instance = manager.get(module_id)
            if instance is not None:
                SERVICES.register(module_id, instance)

    bus.subscribe("system.plugins", register_hotloaded)
    hotkeys = HotkeyManager(bus, config.get("hotkeys", {}))

    from ui.event_bridge import QtEventBridge
    from ui.main_window import MainWindow

    bridge = QtEventBridge(bus)
    window = MainWindow(
        bus, manager, hotkeys, config, bridge, lambda: save_config(args.config, config), services
    )
    window.show()

    def cleanup() -> None:
        manager.shutdown()
        hotkeys.stop()
        idle.shutdown()
        metrics.shutdown()
        executor.shutdown()
        safety.shutdown()
        for name in (
            "audit_log", "task_recorder", "privacy", "help", "form_filler",
            "gaze_keyboard", "voice_adaptation", "simulation", "routines",
            "user_profiles", "face_profiles", "adaptive_engine", "capabilities",
        ):
            service = SERVICES.get(name)
            if service is not None and hasattr(service, "shutdown"):
                service.shutdown()
        for unsubscribe in undo_subscriptions + idle_subscriptions + speech_subscriptions:
            unsubscribe()
        for unsubscribe in (privacy_state_subscription, sensor_indicator_subscription, module_capability_subscription):
            unsubscribe()
        profiles.shutdown()
        bridge.close()
        save_config(args.config, config)

    app.aboutToQuit.connect(cleanup)
    hotkeys.start()
    # Defer until the event loop and GUI bridge are running.  Recognition is
    # queued first: it can only select a profile and never starts a device.
    from PyQt6.QtCore import QTimer

    QTimer.singleShot(0, face_profiles.auto_recognize)
    if config.get("general", {}).get("start_modules_on_launch", True):
        QTimer.singleShot(0, manager.start_enabled)
    return app.exec()


def save_config(path: Path, config: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Preserve last-known-good before atomically replacing.
        backup = path.with_suffix(path.suffix + ".bak")
        if path.exists():
            try:
                backup.write_text(path.read_text(encoding="utf-8-sig"), encoding="utf-8")
            except OSError:
                pass  # backup is best-effort; atomic replace still proceeds
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)
    except OSError as exc:  # pragma: no cover - filesystem dependent
        print(f"Could not save configuration: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
