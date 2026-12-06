from __future__ import annotations

import pytest

from core.adaptive import (
    AdaptiveEngine,
    Capability,
    CapabilityRegistry,
    CapabilityState,
    ProfileValidationError,
    validate_profile,
)
from core.event_bus import EventBus
from core.services import SERVICES


class DummyModule:
    def __init__(self, settings=None):
        self.settings = dict(settings or {})

    def effective_settings(self):
        return dict(self.settings)

    def configure(self, settings):
        self.settings.update(settings)


def make_profile(**overrides):
    profile = {
        "schema_version": 1,
        "profile_id": "test-profile",
        "name": "Test profile",
        "preferences": {"ui_scale_percent": 125},
        "enabled_capabilities": [],
        "module_settings": {"reader": {"rate": 190}},
        "context_rules": [],
        "requires_confirmation": True,
    }
    profile.update(overrides)
    return profile


@pytest.fixture(autouse=True)
def clean_services():
    SERVICES.clear()
    yield
    SERVICES.clear()


def test_profile_validation_normalizes_version_and_settings():
    result = validate_profile(make_profile())
    assert result["schema_version"] == 1
    assert result["module_settings"]["reader"]["rate"] == 190


@pytest.mark.parametrize("bad", [
    make_profile(module_settings={"eye": {"enabled": True}}),
    make_profile(preferences={"api_key": "do-not-store"}),
    make_profile(schema_version=2),
    make_profile(profile_id="bad id"),
])
def test_profile_validation_rejects_unsafe_or_invalid_data(bad):
    with pytest.raises(ProfileValidationError):
        validate_profile(bad)


def test_capability_requires_permission_and_verified_availability():
    registry = CapabilityRegistry(current_platform="windows")
    registry.register(Capability(
        capability_id="camera.capture", platform="windows",
        state=CapabilityState.AVAILABLE, requires_permission=True,
        permission_granted=False,
    ))
    assert registry.is_usable("camera.capture") is False
    registry.update("camera.capture", permission_granted=True)
    assert registry.is_usable("camera.capture") is True
    registry.update("camera.capture", state=CapabilityState.NOT_TESTED)
    assert registry.is_usable("camera.capture") is False


def test_eye_settings_blocked_when_camera_capability_is_not_verified():
    bus = EventBus()
    registry = CapabilityRegistry(bus, current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    profile = make_profile(module_settings={"eye": {"dwell_ms": 1200}})
    proposal = engine.evaluate(profile)
    assert "eye" not in proposal.changes
    assert proposal.blocked[0]["required_capabilities"] == ["camera.capture"]
    engine.shutdown()
    registry.shutdown()


def test_manual_override_wins_over_profile_value():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    proposal = engine.evaluate(
        make_profile(), manual_overrides={"reader": {"rate": 215}}
    )
    assert proposal.changes["reader"]["rate"] == 215
    assert "Explicit temporary user overrides" in proposal.reasons[-1]
    engine.shutdown()


def test_apply_requires_approval_and_rollback_restores_settings():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    module = DummyModule({"rate": 150, "volume": 0.8, "enabled": False})
    SERVICES.register("modules", {"reader": module})
    bus.subscribe("module.configure", lambda topic, payload: module.configure(payload["settings"]) if payload["module"] == "reader" else None)

    proposal = engine.evaluate(make_profile())
    pending = engine.apply(proposal.proposal_id, approved=False)
    assert pending["status"] == "confirmation_required"
    assert module.settings["rate"] == 150

    applied = engine.apply(proposal.proposal_id, approved=True)
    assert applied["status"] == "applied"
    assert module.settings["rate"] == 190
    assert module.settings["enabled"] is False

    rolled = engine.rollback(applied["rollback_id"])
    assert rolled["status"] == "rolled_back"
    assert module.settings["rate"] == 150
    assert module.settings["enabled"] is False
    engine.shutdown()


def test_approved_low_risk_context_rule_can_be_applied_without_prompt_only_when_profile_allows():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    profile = make_profile(
        requires_confirmation=False,
        context_rules=[{
            "id": "browser-large-targets",
            "app_contains": "browser",
            "approved": True,
            "risk": "low",
            "module_settings": {"reader": {"rate": 205}},
        }],
    )
    proposal = engine.evaluate(profile, mode="context", app="Firefox Browser")
    assert proposal.changes["reader"]["rate"] == 205
    assert proposal.requires_confirmation is False
    engine.shutdown()


def test_context_mode_requires_match_before_any_preapproved_auto_apply():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    profile = make_profile(requires_confirmation=False)
    proposal = engine.evaluate(profile, mode="context", app="Notepad")
    assert proposal.requires_confirmation is True
    engine.shutdown()


def test_rollback_does_not_overwrite_a_later_manual_change():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    module = DummyModule({"rate": 150, "volume": 0.8})
    SERVICES.register("modules", {"reader": module})
    bus.subscribe("module.configure", lambda topic, payload: module.configure(payload["settings"]) if payload["module"] == "reader" else None)
    proposal = engine.evaluate(make_profile())
    applied = engine.apply(proposal.proposal_id, approved=True)
    assert module.settings["rate"] == 190
    # Simulate the user changing the same setting after the adaptive apply.
    module.configure({"rate": 210})
    rolled = engine.rollback(applied["rollback_id"])
    # The module conflict is reported and the later manual change is kept; the
    # display preferences applied with the same proposal are still reversible,
    # so the combined result is "partial" rather than "conflict".
    assert rolled["status"] == "partial"
    assert module.settings["rate"] == 210
    assert rolled["skipped"][0]["reason"].startswith("Preserved later user changes")
    assert rolled["preferences_restored"] is True
    engine.shutdown()


def test_apply_verifies_that_module_accepted_the_configuration():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)

    class RejectingModule(DummyModule):
        def configure(self, settings):
            # Simulate an adapter rejecting an invalid setting.
            return None

    module = RejectingModule({"rate": 150})
    SERVICES.register("modules", {"reader": module})
    bus.subscribe("module.configure", lambda topic, payload: module.configure(payload["settings"]) if payload["module"] == "reader" else None)
    proposal = engine.evaluate(make_profile())
    result = engine.apply(proposal.proposal_id, approved=True)
    # Profile display preferences are independent of module settings, so a
    # rejected module setting yields "partial" when a preference was applied.
    assert result["status"] == "partial"
    assert result["applied"] == []
    assert result["preferences_applied"] == ["ui_scale_percent"]
    assert "not verified" in result["failed"][0]["reason"]
    engine.shutdown()


def test_apply_publishes_only_bounded_display_preferences():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    published = []
    bus.subscribe("ui.preferences", lambda topic, payload: published.append(payload))
    proposal = engine.evaluate(make_profile(
        module_settings={},
        preferences={
            "ui_scale_percent": 500,
            "font_family": "OpenDyslexic",
            "reduced_motion": True,
            "high_contrast": False,
        },
    ))
    result = engine.apply(proposal.proposal_id, approved=True)

    assert result["status"] == "applied"
    assert published[0]["settings"] == {
        "ui_scale_percent": 200,
        "font_family": "OpenDyslexic",
        "reduced_motion": True,
        "high_contrast": False,
    }
    assert published[0]["rollback_id"] == result["rollback_id"]
    engine.shutdown()


def test_rollback_restores_previously_applied_display_preferences():
    bus = EventBus()
    registry = CapabilityRegistry(current_platform="windows")
    engine = AdaptiveEngine(bus, registry)
    rolled_back = []
    bus.subscribe("ui.preferences.rollback", lambda topic, payload: rolled_back.append(payload))
    proposal = engine.evaluate(make_profile(module_settings={}, preferences={"ui_scale_percent": 125}))
    applied = engine.apply(proposal.proposal_id, approved=True)

    rolled = engine.rollback(applied["rollback_id"])

    assert rolled["status"] == "rolled_back"
    assert rolled["preferences_restored"] is True
    assert rolled_back == [{"rollback_id": applied["rollback_id"]}]
    engine.shutdown()
