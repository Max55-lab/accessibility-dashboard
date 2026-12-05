"""Consent, visible device indicators and one-shot 'delete all data'.

The camera and microphone never start before the user explicitly consents, and
the dashboard shows a visible indicator while either is active.  Everything is
local: deleting data removes the audit journal, caches, profiles and recorded
tasks, and clears the gaze calibration from the in-memory config.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from core.event_bus import EventBus

#: Files that may contain personal data.  Paths are resolved against the
#: project root so the list works from any working directory.
DATA_FILES: tuple[str, ...] = (
    "assets/audit.jsonl",
    "assets/apps.json",
    "assets/context_profiles.json",
    "assets/user_profiles.json",
    "assets/face_profiles.json",
    "assets/tasks.json",
    "assets/form_values.json",
    "assets/voice_adapt.json",
    "assets/gaze_words.json",
    "assets/demo_capture.avi",
    "assets/routines.json",
)


class PrivacyManager:
    """Owns consent state and the destructive privacy reset."""

    def __init__(self, bus: EventBus, config: Optional[Dict[str, Any]] = None, root: Optional[Path] = None) -> None:
        self.bus = bus
        self.config = config if config is not None else {}
        self.root = Path(root) if root else Path(__file__).resolve().parents[1]
        general = self.config.get("general", {}) if isinstance(self.config, dict) else {}
        self.consents: Dict[str, bool] = {
            "camera": bool(general.get("consent_camera", False)),
            "microphone": bool(general.get("consent_microphone", False)),
        }
        self.active: Dict[str, bool] = {"camera": False, "microphone": False}
        self._unsubscribe = (
            bus.subscribe("privacy.consent", self._on_consent),
            bus.subscribe("privacy.indicator", self._on_indicator),
            bus.subscribe("privacy.delete_all", self._on_delete_all),
        )
        self.publish_state()

    # ------------------------------------------------------------------
    def needs_consent(self, kind: str) -> bool:
        return not self.consents.get(kind, False)

    def grant(self, kind: str, granted: bool = True) -> None:
        if kind not in self.consents:
            return
        self.consents[kind] = bool(granted)
        if isinstance(self.config, dict):
            self.config.setdefault("general", {})[f"consent_{kind}"] = bool(granted)
        # Revoked permission disables the dependent capability safely:
        # stop the running module that needs this device and clear its
        # visible indicator.  (Never auto-starts anything.)
        if not granted:
            self._stop_dependent(kind)
        self.publish_state()

    def _stop_dependent(self, kind: str) -> None:
        module_id = {"camera": "eye", "microphone": "voice"}.get(kind)
        if kind in self.active:
            self.active[kind] = False
        from core.services import SERVICES

        manager = SERVICES.get("modules")
        if manager is not None and module_id:
            try:
                if hasattr(manager, "stop_module"):
                    manager.stop_module(module_id)
            except Exception:  # never let privacy action crash the app
                pass
        if module_id:
            self.bus.publish(
                "reader.say",
                {"text": f"Consent revoked; {module_id} stopped.", "critical": True},
            )
        self.bus.publish("privacy.indicator", {"kind": kind, "active": False})

    def set_active(self, kind: str, active: bool) -> None:
        if kind in self.active:
            self.active[kind] = bool(active)
            self.publish_state()

    def publish_state(self) -> None:
        self.bus.publish(
            "privacy.state",
            {
                "consents": dict(self.consents),
                "active": dict(self.active),
                "indicator": self.indicator_text(),
            },
        )

    def indicator_text(self) -> str:
        parts: list[str] = []
        if self.active.get("camera"):
            parts.append("● KAMERA AKTIVNA")
        if self.active.get("microphone"):
            parts.append("● MIKROFON AKTIVAN")
        return "   ".join(parts)

    # ------------------------------------------------------------------
    def _data_path(self, relative: str) -> Path:
        path = Path(relative)
        return path if path.is_absolute() else self.root / path

    def delete_all(self) -> list[str]:
        # Remember what existed before the services run: several ``clear()``
        # implementations rewrite their JSON file, so files must be unlinked
        # *after* the caches are cleared or an empty file would reappear.
        existing = [relative for relative in DATA_FILES if self._data_path(relative).exists()]
        # In-memory data that is persisted only through config.json.
        if isinstance(self.config, dict):
            self.config.setdefault("general", {})["onboarding_done"] = False
            for module in self.config.get("modules", {}).values():
                if isinstance(module, dict):
                    module["calibration"] = None
        # Shared services may hold caches; use the registry without importing
        # concrete classes at module import time.
        from core.services import SERVICES

        for name in (
            "audit_log", "action_history", "metrics", "context_profiles",
            "form_filler", "task_recorder", "routines", "user_profiles",
            "face_profiles",
        ):
            service = SERVICES.get(name)
            if service is None:
                continue
            if name == "audit_log":
                service.clear()
            elif hasattr(service, "clear"):
                service.clear()
            elif hasattr(service, "shutdown"):
                # Profiles/recordings keep their in-memory dicts but the files
                # are gone; a restart starts cleanly.
                pass
        # Remove the files only now, including empty files rewritten by clear().
        for relative in DATA_FILES:
            path = self._data_path(relative)
            try:
                if path.is_dir():
                    import shutil

                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                continue
        removed = list(existing)
        self.bus.publish("privacy.deleted", {"removed": removed})
        self.bus.publish("reader.say", {"text": "All local personal data was deleted."})
        return removed

    # ------------------------------------------------------------------
    def _on_consent(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.grant(str(payload.get("kind", "")), bool(payload.get("granted", True)))
        elif isinstance(payload, str):
            self.grant(payload, True)

    def _on_indicator(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.set_active(str(payload.get("kind", "")), bool(payload.get("active", False)))

    def _on_delete_all(self, topic: str, payload: Any) -> None:
        self.delete_all()

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
