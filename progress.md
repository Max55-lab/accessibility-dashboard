# Progress Log

Use this file as the chronological record of work performed, files changed, validation results, and errors.

## Session: 2026-11-27

### Phase 1: Requirements & Discovery

- **Status:** complete
- **Started:** 2026-11-27
- Actions taken:
  - Confirmed scope with user: implement localization, autostart and critical speech fallback.
  - Checked planning files: none existed; helper scripts blocked by execution policy; templates copied manually.
  - Inspected existing docs/roadmap and prior verification state (120 tests passing).
- Files created/modified:
  - `task_plan.md`, `findings.md`, `progress.md`

### Phase 2: Planning & Structure

- **Status:** complete
- Actions taken:
  - Chose runtime `.ts` parsing over `lrelease`/`QTranslator`.
  - Separated OS autostart from module startup.
  - Limited local critical speech to JAWS/VoiceOver silent delegates.
- Files created/modified:
  - `task_plan.md`, `findings.md`

### Phase 3: Implementation

- **Status:** complete
- Actions taken:
  - Added `ui/localization.py` with source→translation and reverse maps; wired MainWindow and SettingsDialog.
  - Added `core/autostart.py` for Windows/XDG/launchd, invoked only after explicit Settings save.
  - Added `speech.critical_fallback` in `core/external_speech.py`, `critical` propagation through `SpeechEngine` and `ScreenReader`, and safety/emergency markers.
  - Updated config defaults and `i18n/dashboard_bs_BA.ts` with new strings.
- Files created/modified:
  - `ui/localization.py`, `ui/main_window.py`, `ui/settings_dialog.py`, `ui/panels.py`, `ui/accessibility.py`
  - `core/autostart.py`, `core/external_speech.py`, `core/event_bus.py`, `core/safety.py`
  - `modules/screen_reader/adapter.py`, `modules/screen_reader/tts.py`
  - `main.py`, `config.json`, `i18n/dashboard_bs_BA.ts`

### Phase 4: Testing & Verification

- **Status:** complete
- Actions taken:
  - Added 16 offline tests in `tests/test_next_batch.py`, including immediate language change in Settings.
  - Ran compile check and full pytest suite as separate commands.
  - Confirmed config/default parity for `general` and `modules.reader`.
- Files created/modified:
  - `tests/test_next_batch.py`

### Phase 5: Delivery

- **Status:** complete
- Actions taken:
  - Updated README, HOTKEYS and ROADMAP.
  - Reviewed changed code paths; GUI was not launched.
- Files created/modified:
  - `README.md`, `docs/HOTKEYS.md`, `docs/ROADMAP.md`, `task_plan.md`, `findings.md`, `progress.md`

## Test Results

| Test | Input | Expected | Actual | Status |
|------|-------|----------|--------|--------|
| Prior suite | `python -m pytest -q` | 120 passed | 120 passed | pass |
| First new suite run | `python -m pytest -q` | all green | 2 test-code failures | fixed |
| Second new suite run | `python -m pytest -q` | all green | 1 real bug: language switch | fixed |
| Final suite | `python -m pytest -q` | all green | 136 passed in 6.73s | pass |
| Compile check | `python -m compileall -q core modules ui main.py tests` | no output | no output | pass |

## Error Log

| Timestamp | Error | Attempt | Resolution |
|-----------|-------|---------|------------|
| 2026-11-27 | PowerShell execution policy blocked planning scripts | 1 | Used shipped templates manually |
| 2026-11-27 | `QListWidget.itemText()` used in test | 1 | Replaced with `nav.item(0).text()` |
| 2026-11-27 | Fake Windows registry lacked module-level methods | 1 | Added `SetValueEx` / `DeleteValue` / `QueryValueEx` |
| 2026-11-27 | Live switch back to English kept translated labels | 1 | Added `Localizer.restore()` and reverse map |

## 5-Question Reboot Check

| Question | Answer |
|----------|--------|
| Where am I? | Phase 5, complete |
| Where am I going? | Delivery only |
| What's the goal? | Real UI translation, explicit autostart, critical local speech fallback |
| What have I learned? | See findings.md |
| What have I done? | See phase logs above |

## Session: 2026-11-27 (face-based profile selection)

### Phase 1 & 2: Discovery and design

- **Status:** complete
- Inspected `UserProfiles` (switch strips `enabled`), `PrivacyManager` (consent + indicator + delete-all), `GazeProcessor` (legacy/Tasks MediaPipe), and `PrivacyPanel`.
- Decided on a curated landmark geometry vector, two independent opt-ins and `user.switch` as the only output.

### Phase 3: Implementation

- **Status:** complete
- Added `core/face_profiles.py` (enroll, recognize, auto_recognize, gating, privacy delete, bus handlers).
- Added `allow_download` and a public `landmarks()` step to `GazeProcessor`; offline mode never fetches a model.
- Wired config keys, service registry, startup one-shot, privacy file deletion and `PrivacyPanel` controls (including threshold and frame count).
- Extended `i18n/dashboard_bs_BA.ts` with 11 new PrivacyPanel strings.

### Phase 4: Testing & verification

- **Status:** complete
- Added 18 offline tests in `tests/test_face_profiles.py` (fake landmarks and fake camera only).
- `python -m pytest -q` → **154 passed in 4.21s**; compileall clean.

### Phase 5: Delivery

- **Status:** complete
- Updated README, HOTKEYS, ROADMAP and planning files. GUI was not launched.

### Test results (this task)

| Test | Input | Expected | Actual | Status |
|------|-------|----------|--------|--------|
| First run | `python -m pytest -q` | all green | 12 failures + 2 teardown errors (test code) | fixed |
| Final suite | `python -m pytest -q` | all green | 154 passed in 4.21s | pass |
| Compile check | `python -m compileall -q core modules ui main.py tests` | no output | no output | pass |

### Error log (this task)

| Timestamp | Error | Resolution |
|-----------|-------|------------|
| 2026-11-27 | `TemporaryDirectory.close()` used in teardown | Switched to `cleanup()` |
| 2026-11-27 | Synthetic faces too similar for threshold | Stronger test perturbation; default threshold 0.95 |
| 2026-11-27 | Privacy test wrote face file outside `assets/` | Write to shipped relative path before `delete_all()` |
| 2026-11-27 | UI assertion looked for lowercase "kameru" in English message | Assert "camera" instead |

---

*Update this file after completing a phase, running validation, or encountering an error.*
