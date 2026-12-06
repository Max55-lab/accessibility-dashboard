"""Deterministic, permission-aware adaptive profile evaluation and application.

The engine only changes settings through the existing EventBus/ModuleManager.
It never starts modules, opens sensors, or requests OS permissions.
"""

from __future__ import annotations

import time
import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, Optional

from core.adaptive.capabilities import CapabilityRegistry
from core.adaptive.profiles import ProfileValidationError, validate_profile
from core.event_bus import EventBus
from core.services import SERVICES


@dataclass
class AdaptationProposal:
    proposal_id: str
    profile_id: str
    mode: str
    app: str
    changes: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    preferences: Dict[str, Any] = field(default_factory=dict)
    blocked: list[Dict[str, Any]] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    risk: str = "low"
    requires_confirmation: bool = True
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AdaptiveEngine:
    """Evaluates profiles and applies explicitly approved, reversible settings."""

    MODULEREQS = {
        # Sensor-driven modules are the only ones gated here. App discovery and
        # UI control remain configurable without claiming that their native
        # accessibility tree is currently available.
        "eye": ("camera.capture",),
        "voice": ("microphone.capture",),
    }

    def __init__(self, bus: EventBus, capabilities: Optional[CapabilityRegistry] = None) -> None:
        self.bus = bus
        self.capabilities = capabilities or CapabilityRegistry(bus)
        self.capabilities.seed_platform_baseline()
        self._proposals: Dict[str, AdaptationProposal] = {}
        self._applied: Dict[str, Dict[str, Any]] = {}
        self._unsubscribe = (
            bus.subscribe("adaptive.evaluate", self._on_evaluate),
            bus.subscribe("adaptive.apply", self._on_apply),
            bus.subscribe("adaptive.rollback", self._on_rollback),
        )

    def evaluate(
        self,
        profile: Dict[str, Any],
        *,
        mode: str = "guided",
        app: str = "",
        manual_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> AdaptationProposal:
        normalized = validate_profile(profile)
        mode = str(mode).lower()
        app = str(app or "")
        if mode not in {"manual", "guided", "context"}:
            raise ValueError("mode must be manual, guided or context")

        changes: Dict[str, Dict[str, Any]] = deepcopy(normalized["module_settings"])
        reasons = [f"Base settings from profile '{normalized['name']}'."]
        risk = "low"
        context_rule_matched = False

        if mode == "context" and app:
            app_key = app.casefold()
            matching = [
                rule for rule in normalized["context_rules"]
                if rule["app_contains"] in app_key
            ]
            # Longest match first; stable ordering breaks ties by declaration order.
            # Apply broader rules first so the most specific match wins.
            matching.sort(key=lambda rule: len(rule["app_contains"]))
            for rule in matching:
                context_rule_matched = True
                for module_id, values in rule["module_settings"].items():
                    changes.setdefault(module_id, {}).update(deepcopy(values))
                reasons.append(
                    f"Context rule '{rule['id']}' matched '{rule['app_contains']}' (risk: {rule['risk']})."
                )
                if rule["risk"] == "high":
                    risk = "high"
                elif rule["risk"] == "medium" and risk != "high":
                    risk = "medium"
                if not rule["approved"] or rule["risk"] != "low":
                    reasons.append("Context rule needs explicit approval before application.")

        # Explicit temporary overrides always win over profile/context settings.
        if manual_overrides:
            validated_overrides = validate_profile({
                "schema_version": 1,
                "profile_id": "temporary-overrides",
                "name": "Temporary overrides",
                "module_settings": manual_overrides,
            })["module_settings"]
        else:
            validated_overrides = {}
        for module_id, values in validated_overrides.items():
            changes.setdefault(str(module_id), {}).update(deepcopy(values))
        if manual_overrides:
            reasons.append("Explicit temporary user overrides take precedence.")

        blocked: list[Dict[str, Any]] = []
        permitted: Dict[str, Dict[str, Any]] = {}
        for module_id, values in changes.items():
            required = self.MODULEREQS.get(module_id, ())
            missing = [cap for cap in required if not self.capabilities.is_usable(cap)]
            if missing:
                blocked.append({
                    "module": module_id,
                    "required_capabilities": list(missing),
                    "reason": "Required capability is unavailable, permission-blocked or not tested.",
                })
                continue
            # A final guard: profiles may configure modules but never toggle their lifecycle.
            safe_values = {key: value for key, value in values.items() if key != "enabled"}
            if safe_values:
                permitted[module_id] = safe_values

        requires_confirmation = (
            mode != "context"
            or not context_rule_matched
            or normalized["requires_confirmation"]
            or risk != "low"
            or any(
                not rule["approved"] or rule["risk"] != "low"
                for rule in normalized["context_rules"]
                if rule["app_contains"] in app.casefold()
            )
        )
        proposal = AdaptationProposal(
            proposal_id=str(uuid.uuid4()),
            profile_id=normalized["profile_id"],
            mode=mode,
            app=str(app),
            changes=permitted,
            preferences=deepcopy(normalized["preferences"]),
            blocked=blocked,
            reasons=reasons,
            risk=risk,
            requires_confirmation=requires_confirmation,
        )
        self._proposals[proposal.proposal_id] = proposal
        self.bus.publish("adaptive.proposal", proposal.to_dict())
        return proposal

    def apply(self, proposal_id: str, *, approved: bool = False) -> Dict[str, Any]:
        proposal = self._proposals.get(str(proposal_id))
        if proposal is None:
            return {"status": "not_found", "proposal_id": str(proposal_id)}
        if proposal.requires_confirmation and not approved:
            result = {"status": "confirmation_required", "proposal_id": proposal.proposal_id}
            self.bus.publish("adaptive.result", result)
            return result
        preferences = self._safe_preferences(proposal.preferences)
        if not proposal.changes and not preferences:
            result = {
                "status": "no_changes",
                "proposal_id": proposal.proposal_id,
                "blocked": deepcopy(proposal.blocked),
            }
            self.bus.publish("adaptive.result", result)
            return result

        modules = SERVICES.get("modules", {}) or {}
        snapshots: Dict[str, Dict[str, Any]] = {}
        applied: list[str] = []
        failed: list[Dict[str, str]] = []
        for module_id, settings in proposal.changes.items():
            module = modules.get(module_id) if isinstance(modules, dict) else None
            if module is None:
                failed.append({"module": module_id, "reason": "Module is not loaded."})
                continue
            try:
                previous = dict(module.effective_settings()) if hasattr(module, "effective_settings") else dict(getattr(module, "settings", {}))
                previous.pop("enabled", None)
                safe_settings = dict(settings)
                safe_settings.pop("enabled", None)
                snapshots[module_id] = {
                    "previous": previous,
                    "applied": deepcopy(safe_settings),
                }
                self.bus.publish("module.configure", {"module": module_id, "settings": safe_settings})
                after = dict(module.effective_settings()) if hasattr(module, "effective_settings") else dict(getattr(module, "settings", {}))
                rejected = [key for key, value in safe_settings.items() if after.get(key) != value]
                if rejected:
                    failed.append({"module": module_id, "reason": "Settings were not verified after configuration: " + ", ".join(rejected)})
                    continue
                applied.append(module_id)
            except Exception as exc:
                failed.append({"module": module_id, "reason": str(exc)})

        rollback_id = str(uuid.uuid4()) if (applied or preferences) else ""
        if rollback_id:
            self._applied[rollback_id] = {
                "snapshots": snapshots,
                "applied": list(applied),
                "preferences": deepcopy(preferences),
                "proposal": proposal.proposal_id,
            }
        if preferences and rollback_id:
            # The GUI stores the previous general settings under rollback_id so
            # a later rollback can restore UI scale, font and motion settings.
            self.bus.publish(
                "ui.preferences",
                {"settings": deepcopy(preferences), "rollback_id": rollback_id},
            )
        result = {
            "status": "applied" if (applied or preferences) and not failed else "partial" if (applied or preferences) else "failed",
            "proposal_id": proposal.proposal_id,
            "applied": applied,
            "preferences_applied": sorted(preferences),
            "failed": failed,
            "blocked": deepcopy(proposal.blocked),
            "rollback_id": rollback_id,
        }
        self.bus.publish("adaptive.result", result)
        self.bus.publish("audit.event", {
            "kind": "adaptive.apply",
            "profile_id": proposal.profile_id,
            "proposal_id": proposal.proposal_id,
            "modules": applied,
            "preferences": sorted(preferences),
            "local_only": True,
        })
        return result

    @staticmethod
    def _safe_preferences(preferences: Dict[str, Any]) -> Dict[str, Any]:
        """Keep only the bounded general-UI preferences this engine may apply.

        Profiles may carry arbitrary display preferences, but only these keys
        are written into ``config["general"]`` by the GUI.  Values are clamped
        or type-checked so a malformed profile cannot break the interface.
        """

        safe: Dict[str, Any] = {}
        if not isinstance(preferences, dict):
            return safe
        for key in ("ui_scale_percent", "font_family", "high_contrast", "reduced_motion"):
            if key not in preferences:
                continue
            value = preferences[key]
            if key == "ui_scale_percent":
                try:
                    number = int(value)
                except (TypeError, ValueError):
                    continue
                safe[key] = max(80, min(200, number))
            elif key == "font_family":
                text = str(value or "").strip()
                if len(text) <= 80:
                    safe[key] = text
            elif isinstance(value, bool):
                safe[key] = value
        return safe

    def rollback(self, rollback_id: str) -> Dict[str, Any]:
        record = self._applied.get(str(rollback_id))
        if record is None:
            return {"status": "not_found", "rollback_id": str(rollback_id)}
        modules = SERVICES.get("modules", {}) or {}
        restored: list[str] = []
        skipped: list[Dict[str, str]] = []
        for module_id in record["applied"]:
            module = modules.get(module_id) if isinstance(modules, dict) else None
            if module is None:
                skipped.append({"module": module_id, "reason": "Module is no longer loaded."})
                continue
            try:
                snapshot = record["snapshots"].get(module_id, {})
                previous = dict(snapshot.get("previous", {}))
                applied_values = dict(snapshot.get("applied", {}))
                current = dict(module.effective_settings()) if hasattr(module, "effective_settings") else dict(getattr(module, "settings", {}))
                restore_values: Dict[str, Any] = {}
                conflicts: list[str] = []
                for key, applied_value in applied_values.items():
                    if current.get(key) != applied_value:
                        conflicts.append(key)
                    elif key in previous:
                        restore_values[key] = previous[key]
                if restore_values:
                    self.bus.publish("module.configure", {"module": module_id, "settings": restore_values})
                    restored.append(module_id)
                if conflicts:
                    skipped.append({"module": module_id, "reason": "Preserved later user changes to: " + ", ".join(conflicts)})
                elif not restore_values:
                    skipped.append({"module": module_id, "reason": "No values were eligible for rollback."})
            except Exception as exc:
                skipped.append({"module": module_id, "reason": str(exc)})
        preferences_restored = bool(record.get("preferences"))
        if preferences_restored:
            self.bus.publish("ui.preferences.rollback", {"rollback_id": str(rollback_id)})
        status = (
            "rolled_back" if (restored or preferences_restored) and not skipped
            else "partial" if (restored or preferences_restored)
            else "conflict" if skipped
            else "failed"
        )
        result = {
            "status": status,
            "rollback_id": str(rollback_id),
            "restored": restored,
            "preferences_restored": preferences_restored,
            "skipped": skipped,
        }
        self.bus.publish("adaptive.result", result)
        self.bus.publish("audit.event", {"kind": "adaptive.rollback", "rollback_id": str(rollback_id), "modules": restored, "local_only": True})
        if not skipped:
            self._applied.pop(str(rollback_id), None)
        return result

    def _on_evaluate(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        try:
            self.evaluate(
                payload.get("profile", {}),
                mode=payload.get("mode", "guided"),
                app=payload.get("app", ""),
                manual_overrides=payload.get("manual_overrides"),
            )
        except Exception as exc:
            self.bus.error("AdaptiveEngine", f"Could not evaluate profile: {exc}", exc)

    def _on_apply(self, topic: str, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        self.apply(str(payload.get("proposal_id", "")), approved=bool(payload.get("approved", False)))

    def _on_rollback(self, topic: str, payload: Any) -> None:
        rollback_id = payload.get("rollback_id", "") if isinstance(payload, dict) else str(payload or "")
        self.rollback(str(rollback_id))

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._proposals.clear()
        self._applied.clear()
