# NEXUS ACCESS — Test Strategy

**Version:** 1.0 — proposed

## 1. Goals

Verify functional correctness, accessibility of the NEXUS UI, safety, offline behavior, module isolation and platform-specific compatibility. Automated tests alone cannot establish usability for disabled people; testing with people who use assistive technologies is required.

## 2. Test levels

### Unit
Profile validation, rule evaluation, capability states, permission decisions, action risk classification, rollback and event payload validation.

### Integration
EventBus + ModuleManager, AdaptiveEngine + profiles, ActionExecutor + SafetyGuard, platform adapter + feature module, OCR fallback, screen-reader delegation and module failure isolation.

### UI/accessibility
Keyboard-only operation, visible focus, screen-reader names/roles/states, scalable text, contrast, reduced motion, accessible errors, onboarding and emergency stop.

### Platform
Separate Windows, macOS and Linux test runs. Linux must include named desktop environments/session types where supported.

### Manual usability
Sessions with users with varied access needs, including combined needs. Record task completion, errors, assistance required, fatigue/effort feedback and qualitative observations with consent.

## 3. Core acceptance scenarios

| ID | Scenario | Expected result |
|---|---|---|
| T-001 | Complete onboarding without mouse | All required steps reachable and operable by supported alternative input. |
| T-002 | Complete onboarding without speech | No mandatory voice step. |
| T-003 | Camera permission denied | Eye module reports permission state; other inputs remain usable. |
| T-004 | Microphone unavailable | Voice module fails gracefully; other modules remain active. |
| T-005 | One module crashes | Core and unrelated modules continue; error is visible. |
| T-006 | Switch between Simple/Advanced | No configuration loss. |
| T-007 | Combine profiles | Deterministic merge; conflicts are surfaced. |
| T-008 | Context rule conflicts with manual override | Manual override wins. |
| T-009 | Roll back adaptive change | Previous NEXUS-managed value restored. |
| T-010 | Trigger emergency stop | Active NEXUS input/automation stops promptly. |
| T-011 | Offline startup | Core UI, profiles and installed local features start without network. |
| T-012 | App lacks accessibility tree | OCR fallback is labelled as uncertain and not presented as semantic data. |
| T-013 | Drag-only target | Alternative offered only if a safe supported operation exists; otherwise limitation explained. |
| T-014 | Screen reader active | NEXUS avoids duplicate speech where bridge supports detection. |
| T-015 | Delete local data | Report accurately lists removed and retained/unremovable data. |
| T-016 | Platform permission missing | Capability marked permission_required, not available. |

## 4. Accessibility review checklist

- Logical heading and navigation structure.
- All controls have accessible names and roles.
- Keyboard focus is visible and ordered.
- No keyboard traps.
- Controls are large enough and spaced appropriately.
- Color is not the only status indicator.
- Motion can be reduced or disabled.
- Notifications do not disappear before users can access them.
- Errors explain the problem and a recovery action.
- Simple Mode is not less accessible than Advanced Mode.
- Voice, gaze, switch and keyboard workflows are independently testable.

## 5. Metrics

Collect only local, minimized and preferably opt-in evaluation data:
- task completion rate;
- task duration;
- number of errors/retries;
- input method used;
- number of assistance prompts;
- user-reported effort and comfort.

Do not interpret metrics as diagnosis or ability scoring. Avoid collecting raw audio, video, typed content or screen contents.

## 6. Release gates

A release is blocked if:
- P0 tests fail;
- emergency stop or permission checks fail;
- secrets appear in logs/config;
- a supported platform has no test record;
- a feature is advertised without implementation evidence;
- a known accessibility blocker remains in a core workflow without documented mitigation.

## 7. Test reporting

Each report records commit SHA, OS/build, hardware, dependency versions, permissions, test suite, pass/fail/skip counts, manual test notes and known limitations. Historical test counts must not be presented as current results without rerunning tests.
