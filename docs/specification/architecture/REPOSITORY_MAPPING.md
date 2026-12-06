# NEXUS ACCESS — Existing Repository Mapping

**Repository:** `Max55-lab/modular-accessibility-dashboard`  
**Branch target:** `feature/nexus-access-specification`  
**Status:** mapping based on repository files/documentation inspected during specification preparation. This is not a full code audit or implementation certification.

## 1. Preserve the existing foundation

| Existing path | Documented responsibility | Recommendation |
|---|---|---|
| `main.py` | Startup, config, services and UI lifecycle | Keep; later reduce composition complexity if needed. |
| `core/module_base.py` | Module contract | Keep and extend capability metadata carefully. |
| `core/module_manager.py` | Module lifecycle | Keep; add dependency/capability validation. |
| `core/event_bus.py` | Thread-safe pub/sub | Keep; formalize topic schemas and threading rules. |
| `core/action_executor.py` | Shared action execution | Keep as controlled action boundary; strengthen typed requests and results. |
| `core/action_history.py` | Undo/redo history | Keep; define privacy/retention behavior. |
| `core/safety.py` | Destructive-action guard/emergency lock | Keep and review risk model. |
| `core/privacy.py` | Consent, indicators, deletion | Keep and audit deletion coverage. |
| `core/user_profiles.py` | Per-person settings | Extend with versioned profile schema. |
| `core/context_profiles.py` | Per-application settings | Integrate with AdaptiveEngine. |
| `core/input_arbitrator.py` | Cross-input arbitration | Keep; validate conflict/cooldown behavior. |
| `core/metrics.py` | Local evaluation counters | Keep; ensure data minimization and opt-in policy. |
| `core/ocr.py` | OCR fallback | Keep; expose confidence and uncertainty. |
| `core/gaze_keyboard.py` | On-screen keyboard and prediction | Improve language/resource reporting. |
| `core/form_filler.py` | Fill labelled fields from local data | Security review; never store credentials. |
| `core/voice_adaptation.py` | Voice threshold/correction | Review privacy and consent. |
| `core/idle_monitor.py` | Pause heavy input after inactivity | Ensure it never disables a user's only available input unexpectedly. |

## 2. Existing modules

| Existing path | Documented capability | Recommendation |
|---|---|---|
| `modules/voice_control/` | Vosk speech and command registry | Improve model/language availability reporting; preserve offline option. |
| `modules/eye_tracker/` | MediaPipe gaze, calibration, smoothing | Add calibration quality, user comfort and fallback handling. |
| `modules/screen_reader/` | UIA/AT-SPI/AX backends and TTS | Strengthen platform-specific validation and reader delegation. |
| `modules/switch_access/` | Linear scanning | Add grouping/scan strategies only after usability tests. |
| `modules/app_bridge/` | App discovery and launch/focus | Keep separate from accessibility-tree inspection. |
| `modules/app_control/` | Active window control tree and OCR fallback | Add confidence, safe action and unsupported-state reporting. |

## 3. Existing UI

| Existing path | Recommendation |
|---|---|
| `ui/main_window.py` | Evolve into shared shell with mode selection. |
| `ui/accessibility.py` | Treat as foundational; add automated checks. |
| `ui/onboarding.py` | Add no-mouse/no-voice onboarding tests. |
| `ui/module_panel.py` | Reuse for Advanced Mode where appropriate. |
| `ui/panels.py` | Reuse module settings panels. |
| `ui/app_panels.py` | Reuse app inventory/control views. |
| `ui/extended_panels.py` | Audit assistant, privacy, routines and keyboard pages. |
| `ui/system_panels.py` | Reuse health/history/training pages, with truthful status labels. |
| `ui/settings_dialog.py` | Keep settings discoverable in both modes. |
| `ui/localization.py`, `i18n/` | Extend translations and externalize new strings. |
| `ui/theme.py` | Add scalable, high-contrast and reduced-motion behavior. |

## 4. Proposed additions

Add only when implementation begins:
- `core/adaptive/engine.py`
- `core/adaptive/rules.py`
- `core/adaptive/capability_registry.py`
- `core/adaptive/recommendations.py`
- `core/profiles/profile_schema.py`
- `core/accessibility/notification_manager.py`
- `core/accessibility/focus_manager.py`
- `core/accessibility/diagnostics.py`
- `platform_adapters/windows/`
- `platform_adapters/macos/`
- `platform_adapters/linux/`
- optional modules for captions, document access, braille and hardware support.

Do not move existing files merely to match a proposed folder diagram. First establish import boundaries, tests and a migration plan. New code may initially fit the current structure.

## 5. Audit tasks before coding

1. Fetch the complete current tree and inspect every module implementation.
2. Run all existing tests on a clean environment.
3. Record actual dependencies and Python support range.
4. Inspect EventBus threading and payload contracts.
5. Inspect ActionExecutor security boundaries and all direct input-injection paths.
6. Verify profile persistence, schema migration and deletion coverage.
7. Verify module shutdown and crash isolation.
8. Build platform test matrix from actual supported environments.
9. Reconcile README claims with implementation and test evidence.
10. Create ADRs for any architectural changes.

## 6. Status vocabulary

Use these labels in project documentation:
- **Documented:** described in README/docs.
- **Implemented:** corresponding code exists.
- **Tested:** automated or manual test evidence exists.
- **Validated:** tested on a named OS/hardware/software environment.
- **Planned:** accepted requirement without implementation evidence.

Do not use these labels interchangeably.
