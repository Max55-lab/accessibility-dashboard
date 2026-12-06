# NEXUS ACCESS — Adaptive Engine

**Version:** 1.0 — proposed design

## 1. Purpose

The Adaptive Engine coordinates user-selected profiles and technical context to recommend or apply accessibility configuration. It does not diagnose users or infer medical conditions.

## 2. Inputs

- Explicit user preferences and selected profile bundles.
- Available hardware and module capabilities.
- Active application/context only where permitted.
- User-selected interaction goals (for example: reduce precision demands).
- Permission state, module health and platform support.
- Manual temporary overrides.

The engine must not infer disability, fatigue, emotional state or health status from camera, voice, usage patterns or behavior.

## 3. Profile model

A profile is a versioned, user-owned configuration bundle.

Suggested profile categories are optional templates, not identity labels:
- Vision assistance
- Motor assistance
- Hearing assistance
- Cognitive/focus assistance
- Lower-effort interaction
- Custom

Profiles can be combined. The actual settings—not the profile name—determine behavior. Users may rename or delete templates.

Example conceptual schema:

```json
{
  "schema_version": 1,
  "profile_id": "custom-01",
  "name": "My setup",
  "enabled": true,
  "preferences": {
    "preferred_inputs": ["switch", "keyboard"],
    "ui_scale_percent": 125,
    "reduced_motion": true
  },
  "module_settings": {},
  "context_rules": [],
  "requires_confirmation": true
}
```

This is an illustrative schema; implementation must validate fields, types, ranges and module identifiers.

## 4. Adaptation modes

### Manual
User changes settings. The engine validates and applies only permitted settings.

### Guided
Engine evaluates available capabilities and user-selected goals, then produces recommendations with:
- reason;
- expected effect;
- required permissions;
- affected modules/settings;
- known limitations;
- reversibility.

### Context-aware
Engine detects permitted technical context such as active application, connected input device or user-selected mode. It may recommend a context profile. Automatic application is limited to pre-approved, low-risk rules.

## 5. Decision pipeline

1. Receive profile/context/capability event.
2. Validate schema and source.
3. Resolve capability availability and permission state.
4. Evaluate rules deterministically.
5. Build a proposed change set.
6. Classify risk and required confirmation.
7. Present recommendation or apply pre-approved low-risk changes.
8. Record the result locally.
9. Offer rollback and restore prior configuration.

## 6. Rule priorities and conflicts

Suggested precedence:
1. Emergency stop and safety restrictions.
2. Explicit temporary user override.
3. Explicit user profile.
4. Approved application-specific context rule.
5. General recommendation/default.

Conflicting rules must be surfaced; never resolve a conflict by silently overriding an explicit user preference. Provide deterministic ordering and tests.

## 7. Capability states

- `available`
- `unavailable`
- `permission_required`
- `unsupported`
- `degraded`
- `not_tested`

Do not equate “module discovered” with “feature works.” A capability is available only after its dependencies and required runtime checks succeed.

## 8. Rollback

Every applied settings change should capture the prior value, new value, source rule, timestamp and result. Rollback must restore only settings NEXUS changed and must not overwrite later user changes. If restoration cannot be verified, explain that limitation.

## 9. Example

User selects a lower-precision interaction goal. The engine detects a supported gaze module and switch module. It recommends dwell activation and switch scanning, explains camera/switch requirements, and lets the user choose. It does not enable the camera without consent. If gaze tracking fails, the switch/keyboard path remains available.

## 10. Acceptance tests

- Combined profiles produce deterministic merged settings.
- Explicit user override wins over context recommendation.
- Missing capability is never enabled.
- Camera/microphone consent is required.
- High-risk action requires confirmation.
- Rollback restores the previous NEXUS-managed setting.
- Invalid profile is rejected without corrupting the saved profile.
- Context rule cannot infer medical/health state.
