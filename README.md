# Accessibility Dashboard

A modular accessibility desktop application designed for Windows, macOS and
Linux. It coordinates existing assistive technologies and native OS APIs
through platform adapters. Cross-platform support is capability- and
permission-dependent and must be validated separately on each OS; the project
does not claim unrestricted control of every third-party application.

The core path is designed to work with ordinary built-in equipment: keyboard,
mouse/touchpad, optional built-in microphone and optional built-in webcam. No
specialized eye tracker, EEG headset or virtual controller is required for the
core workflow. Camera and microphone features remain opt-in.

## Architecture: the "Modular Bridge" pattern

```
main.py                     Application entry point, config loading, lifecycle
├── core/
│   ├── module_base.py      Abstract ModuleBase: start() / stop() / configure() / health()
│   ├── module_manager.py   Creates, toggles and configures modules (the hub)
│   ├── event_bus.py        Thread-safe pub/sub bridge (no GUI imports)
│   ├── hotkey_manager.py   Global hotkeys via pynput, conflict detection
│   ├── errors.py           User-facing error types
│   ├── platform_utils.py   Primary-screen size helpers
│   ├── display.py          Multi-monitor geometry (virtual desktop, DPI)
│   ├── services.py         Shared service registry (history, guard, executor, metrics)
│   ├── action_executor.py  ONE entry point for invoke/type/click/scroll/hotkey
│   ├── action_history.py   Shared undo/redo log
│   ├── safety.py           Destructive-action guard + emergency lock
│   ├── idle_monitor.py     Pauses heavy input after inactivity
│   ├── metrics.py          Local-only evaluation counters
│   ├── context_profiles.py Per-application settings snapshots
│   ├── user_profiles.py    Per-person settings snapshots (shared PC)
│   ├── face_profiles.py    Optional offline face signatures -> profile pick
│   ├── external_speech.py  Delegates speech to NVDA / Orca / JAWS / VoiceOver
│   ├── wake_word.py        Vosk-grammar wake phrase gate (offline)
│   ├── input_arbitrator.py Last-input-wins cooldown across eye/voice/switch
│   ├── adaptive/           Capability registry, profile validation and adaptive engine
│   └── config_tools.py     Config validation + import/export
├── modules/                Adapters (each can run independently)
│   ├── registry.py         Built-in discovery + setuptools entry points
│   ├── eye_tracker/        MediaPipe iris tracking, calibration, dwell/blink
│   ├── voice_control/      Vosk STT + dynamic regex command registry
│   ├── screen_reader/      UIA (Windows) / AT-SPI (Linux) / AX (macOS) + TTS
│   ├── switch_access/      Linear scanning with one switch / spacebar
│   ├── app_bridge/         Discovers ALL installed apps; launch/focus by name
│   └── app_control/        Reads the active window's control tree and invokes it
├── ui/                     PyQt6 dashboard (sidebar + module panels)
│   ├── main_window.py      Unified window, error banner, hotkeys, emergency stop
│   ├── module_panel.py     Generic settings-form builder
│   ├── panels.py           Per-module controls
│   ├── app_panels.py       Application inventory + live control tree pages
│   ├── system_panels.py    History/evaluation, health, training pages
│   ├── adaptive_panel.py   Capability status, profile preview, approval and rollback
│   ├── onboarding.py       First-run wizard
│   ├── settings_dialog.py  Hotkeys, accessibility, config import/export
│   ├── calibration_dialog.py   Five-point gaze calibration wizard
│   ├── accessibility.py    Names controls, binds form labels, manages focus
│   ├── tray.py             Optional system-tray icon (minimize / stop / quit)
│   └── event_bridge.py     Marshals worker-thread events onto the GUI thread
├── core/                   (+ extended services listed below)
├── ui/extended_panels.py   Tasks, privacy, assistant/demo, gaze keyboard pages
├── i18n/                   Qt Linguist source translation (bs-BA)
├── docs/                   Glossary, ADRs and hotkey cheat sheet
├── assets/                 Optional models / icons / sounds
├── config.json             All user settings (hotkeys, sensitivity, commands…)
├── requirements.txt
└── tests/
```

Additional local-only services in `core/`:

| Service | Purpose |
| --- | --- |
| `task_recorder.py` | Record intentions and replay them through the executor |
| `audit_log.py` | Append-only JSONL journal with JSONL/CSV export |
| `privacy.py` | Explicit camera/mic consent, visible indicators, delete-all |
| `form_filler.py` | Fill labelled fields from a local JSON dictionary |
| `dynamic_help.py` | "What next?" and "What can I say now?" from live context |
| `voice_adaptation.py` | "Learn my voice" threshold + misrecognition corrections |
| `gaze_keyboard.py` | On-screen keyboard with offline word prediction (BS/HR/SR) |
| `simulation.py` | Captioned demo mode with optional local screen recording |
| `ocr.py` | Optional local Tesseract fallback for canvas/legacy windows |
| `routines.py` | User-defined recipes with time/app/manual/hotkey triggers |
| `external_speech.py` | Speech bridge: one voice only when NVDA/Orca/JAWS/VoiceOver is running |
| `user_profiles.py` | Named per-person settings for a shared computer |
| `face_profiles.py` | Optional local face signatures that only select a person |
| `wake_word.py` | Optional hands-free activation without a second model or microphone |
| `input_arbitrator.py` | Suppresses the same action arriving from a different input channel |

**Key rule:** an adapter never imports another adapter or PyQt6. Modules
communicate through `EventBus` topics (`module.toggle`, `reader.say`,
`voice.command`, `eye.gaze`, …). A new tool only needs a `ModuleBase` subclass
and one registry entry — the GUI builds its settings form automatically.

## Setup

Requires 64-bit Python 3.10 or newer (tested with Python 3.13.14). A webcam and
microphone are optional and only needed for the corresponding opt-in modules;
the basic dashboard and keyboard workflows do not require them.

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Optional native dependencies (only needed for the matching screen-reader
backend): `comtypes` on Windows, `pyatspi` on Linux,
`pyobjc-framework-ApplicationServices` on macOS. Without them the reader falls
back to reading the dashboard's own Qt widgets and displays a clear warning.

### Speech models

Voice Control uses offline [Vosk models](https://alphacephei.com/vosk/models).
Download one, unpack it, and set **Model path** in the Voice Control panel:

- English: `vosk-model-small-en-us-0.15` (~40 MB, recommended)
- German: `vosk-model-small-de-0.15`
- French: `vosk-model-small-fr-0.22`
- Spanish: `vosk-model-small-es-0.42`

**Note:** Vosk has no official Serbian/Croatian/Bosnian models. Names like
`vosk-model-small-sr-rs-0.15`, `-hr-0.22` or `-bs-0.22` return HTTP 404 — do not
use them. With the English model, use the English command aliases (`click`,
`scroll down`, `type ...`, `open ...`, `stop listening`) or add your own phrases
in the **Commands (JSON)** field.

No speech model is downloaded or hard-coded automatically. If the path is
missing, the panel shows an actionable error instead of crashing.

The **eye tracker** uses MediaPipe FaceMesh on versions < 1.0 and the newer
`FaceLandmarker` Tasks API on MediaPipe >= 1.0. The official
`face_landmarker.task` model is downloaded once to
`assets/models/face_landmarker.task` on first start (or set a custom path in
the Eye Tracking panel). Both APIs expose the same iris landmarks 468–477.

## Using the dashboard

1. **Enable** any module in the Overview or its own tab; modules are fully
   independent (Eye + Voice can run together).
2. **Eye Tracking** → *Start*, then *Calibrate (5 points)*. Look at each dot
   until its sample counter fills, then *Finish & save*. Choose dwell or
   double-blink clicking in the settings form.
3. **Voice Control** → choose a model and language, optionally edit the JSON
   command list (regex-based, Serbian/Croatian/Bosnian aliases included), then
   *Start*. Try “klikni”, “skroluj dole”, “napiši Zdravo”, “otvori chrome”.
4. **Screen Reader** → pick backend `auto`, press *Read focused element* or
   move the mouse over a widget for hover read. With **Use existing screen
   reader** = `auto`, announcements go to NVDA (Windows) or Orca (Linux) when
   they are running, so you never hear two voices; otherwise local `pyttsx3`
   TTS is used. JAWS/VoiceOver are detected and local speech is muted while
   their own accessible output is left to them — except for messages marked
   *critical* (emergency stop, safety lock, errors), which use the local voice
   when **Local voice for critical messages (JAWS/VoiceOver)** is enabled in
   the Screen Reader panel.
5. **Switch Access** → refresh targets, set scan speed/switch key, start;
   press Space (or your switch key) to select the highlighted target.
6. **Adaptive profiles** → inspect capability states, edit/preview a versioned
   profile, review blocked features, then explicitly approve applying settings.
   Applying a profile does not start a camera, microphone or other module;
   later user changes are protected from an older rollback.
7. **Settings / hotkeys** → assign global combinations such as `alt+v`.
   `alt+shift+q` stops every module immediately. The same page now controls
   interface language (applied live), explicit login autostart and whether
   enabled modules start when the dashboard opens.

All settings persist to `config.json` atomically. Errors (disconnected
webcam, missing microphone, absent Vosk model, denied OS permissions) appear
in a banner with a plain-language explanation. A missing native accessibility
backend is reported as unavailable/degraded; the internal Qt fallback is not
misrepresented as cross-application access.

Browser webpage DOM analysis is provided by the optional Chromium Manifest V3
companion in `integrations/browser_companion/` (load unpacked; it requests only
`activeTab`/`scripting`, makes no network calls and stores no page text).
Native UI Automation/AX/AT-SPI can only expose information that the target app
and operating system make available.

## Reference implementations and concepts

| Adapter | Upstream concepts used |
| --- | --- |
| Eye Tracking | [IkmalAzis/ai-eye-control](https://github.com/IkmalAzis/ai-eye-control) (iris ratios, gaze directions, double blink, cooldown), [OjasMore25/eye-tracker-mouse](https://github.com/OjasMore25/eye-tracker-mouse) (EAR blink → click), [Dont-Copy-That-Floppy/Eye-Tracking-Cursor](https://github.com/Dont-Copy-That-Floppy/Eye-Tracking-Cursor) (grid calibration, blink semantics, smoothing need), [Tahsan-Habib/eye-controlled-mouse](https://github.com/Tahsan-Habib/eye-controlled-mouse) (Face Landmarker + One Euro Filter) |
| Voice Control | Talon Voice-style command grammars; Cochlear.ai-style hands-free navigation; Vosk offline STT |
| Screen Reader | [nvaccess/nvda](https://github.com/nvaccess/nvda) (Windows UIA), [GNOME/orca](https://gitlab.gnome.org/GNOME/orca) (AT-SPI), [tollwerk/speakable](https://github.com/tollwerk/speakable) (lightweight TTS concept) |
| Switch Access | Chrome OS Switch Access linear scanning model |

All trademarks belong to their respective owners; this project contains an
original adapter architecture that *uses* these concepts, not copied source.

## Extending it

```python
# my_package/adapter.py
from core.module_base import ModuleBase

class MyModule(ModuleBase):
    module_id = "custom"
    display_name = "My Tool"
    description = "Does something accessible."

    def start(self): ...
    def stop(self): ...
    def configure(self, settings): self.settings.update(settings)
```

Register it in `pyproject.toml`:

```toml
[project.entry-points."accessibility_dashboard.modules"]
custom = "my_package.adapter:MyModule"
```

After reinstalling, it appears in the sidebar automatically. The generic
`ModulePanel` provides start/stop/status; add a subclass in `ui/panels.py` only
if you need custom controls.

## Extended use cases (added in the second pass)

* **UC-05 Semantic reading** — `reader.read_headings()` and `reader.read_table()`
  group cells by accessible role and screen position, independent of the app.
  Say `pročitaj naslove` or `pročitaj tabelu`. BRLTTY output is available when
  `reader.braille_enabled` is on (falls back to speech when unavailable).
* **UC-06 Task recorder** — `Alt+Shift+T` (or `snimi zadatak`) records successful
  intentions, `završi snimanje` saves, `pusti zadatak` replays through the
  executor. Timeline viewer on the **Tasks & evaluation** page.
* **UC-07 Assistant / focus mode** — `Alt+H` answers "Šta dalje?" using the live
  command registry, UI tree and focused app; `Alt+Shift+F` reduces announcements.
* **UC-08 Evaluation report** — CSV/JSON export plus chart data from `Metrics`;
  timeline replay from the recorder. All local.
* **UC-09 Allow/block and guest mode** — `general.allowlist`, `general.blocklist`,
  `general.supervised`. Blocked actions can never be confirmed, even by a
  second input channel. Cross-modal confirmation: voice → switch/eye click.
* **UC-10 Profile bundle** — export/import config, per-app profiles **and**
  per-person profiles as one portable JSON from the **Privacy & consent** page.
* **UC-13 Single voice** — when NVDA, Orca, JAWS or VoiceOver is already active,
  dashboard announcements are delegated to it (NVDA controller DLL / Orca
  D-Bus `SpeakMessage`; JAWS/VoiceOver have no public API). Critical messages
  — emergency stop, safety lock and errors — are handed back to local TTS for
  JAWS/VoiceOver when *Local voice for critical messages* is enabled, while
  NVDA/Orca never hear a duplicate. If an external API fails, local TTS takes
  over rather than leaving the user without speech. The Screen Reader panel
  shows which voice currently owns announcements.
* **UC-14 Shared computer** — on the **Privacy & consent** page, save a named
  profile per person and switch between them. Settings are restored without
  ever starting a module automatically, and per-application overrides are
  reapplied on top. Camera/microphone consent still applies. Optionally enable
  **Use the camera to recognise me** and enrol a face for a saved person: a
  local numeric signature in `assets/face_profiles.json` (no photo, no network)
  can select that profile on startup or on demand. It also needs the existing
  camera consent, never opens the camera by itself, and is a convenience — not
  authentication; use the person combo box to override a wrong guess. Capture
  runs in a background thread, shows progress and disables the face buttons
  while the camera is in use. A running eye tracker on the same camera index
  blocks capture with a clear message. Startup recognition asks before switching
  by default (`face_confirm_on_start`); manual *Recognise now* switches directly.
  `tests/manual/FACE_PROFILES.md` lists the hardware/accessibility checks that
  offline tests cannot cover.
* **UC-11 Routines** — save a chain of existing intents (start a module, apply
  a profile, replay a task, speak a prompt) and trigger it manually, at a time,
  on an app focus event or with `Alt+Shift+U`. The **Routines** page is a visual
  editor: pick a step type from a combo box, fill labelled fields, then use
  **Add / Update / Remove / Move** — no JSON typing required. A read-only JSON
  pane previews the recipe for copy/paste. Definitions still live in
  `assets/routines.json`; say `pokreni rutinu <ime>` as an alternative.
* **UC-12 Real OCR fallback** — when a program exposes no usable UI tree, the
  App Controls page can add locally recognised words as clickable targets.
  Tesseract with Bosnian/Croatian/Serbian language packs is optional; enabling
  it is explicit (`modules.app_control.ocr_enabled`) and nothing is uploaded.
* **UC-08 visual report** — the History page now draws the voice/gaze/switch
  input mix with `QPainter` and offers a slider that scrubs completed tasks.
* **Input robustness** — grammar built from live UI labels, optional confidence
  gate with `Čuo sam: … · Ponovi?` feedback, head-nod/gamepad/sip-and-puff/
  foot-pedal switch sources, auto-recalibration hint on gaze drift, rest mode.
* **Demo & teaching** — `Alt+Shift+D` runs a captioned walkthrough that never
  injects input into real applications; optional MJPEG capture to `assets/`.
* **Privacy by default** — camera/microphone require explicit consent in the
  onboarding wizard or Privacy page; visible status indicators; one-button
  deletion of recordings, per-app and per-person profiles, form values, voice
  training and audit log.

See [docs/PROTOTYPE_CONSOLIDATION_AND_RESEARCH_MAP.md](docs/PROTOTYPE_CONSOLIDATION_AND_RESEARCH_MAP.md)
for the prototype comparison and GitHub research decisions, and
[docs/specification/](docs/specification/) for the user's v1.0 technical specification.
See [docs/HOTKEYS.md](docs/HOTKEYS.md) for the cheat sheet,
[docs/GLOSSARY.md](docs/GLOSSARY.md) for terminology,
[docs/ROADMAP.md](docs/ROADMAP.md) for verified gaps and researched next steps,
and [docs/adr/0001-event-bus.md](docs/adr/0001-event-bus.md) for the architecture
decision. The Qt Linguist source file `i18n/dashboard_bs_BA.ts` is read at
runtime by `ui/localization.py`, so `lrelease` is not required. Add another
`i18n/dashboard_<locale>.ts` file and choose that locale in Settings to extend
the translation without changing the widgets.

## Tests

```bash
python -m pytest -q
# or: python -m unittest discover -s tests -v
```

Tests cover the pure maths, calibration fitting, command parsing, hotkey
validation and module lifecycle without requiring a webcam, microphone or
display. The universal-bridge tests also cover desktop-file parsing, app-name
resolution, undo callbacks, the safety guard, config validation and metrics.
Extended tests cover task recording/replay, audit export, consent and
delete-all, form filling, dynamic help, CSV reports, policy enforcement,
profile bundles, voice adaptation, gaze prediction, semantic reading,
simulation, OCR conversion, routines, the visual step editor, speech delegation,
per-person profiles, profile/voice voice commands and hotkeys, hotkey
preservation, screen-reader names and keyboard page switching, wake-word grammar,
input arbitration, tray-aware close handling, native backend fixes, modal focus
restoration, plus an offscreen construction of all 15 GUI pages.

---

## Application-agnostic control (the key requirement)

The dashboard is **not** a collection of app-specific macros. It uses one
pipeline for every program the user already has:

```mermaid
flowchart LR
    A[Any installed app] --> B[AppBridge: OS discovery]
    B --> C[Inventory: name + path + icon]
    C --> D[AppControl: native UI tree / OCR fallback]
    D --> E[Voice · Eye · Switch choose a target]
    E --> F[ActionExecutor: invoke / type / click / scroll]
    F --> G[Verify by re-reading the screen]
    G --> H[History + TTS confirmation + Undo]
```

`AppBridge` reads Start Menu/registry on Windows, `/Applications` on macOS and
`.desktop` files on Linux. Nothing is hardcoded, so a program installed next
week appears after **Refresh apps** (or the spoken `osveži aplikacije`).

`AppControl` asks the native accessibility API for the current window's
controls. A control's own accessible name becomes a voice command:
`klikni <ime>`, `aktiviraj <ime>`, `prebaci na <app>`. The same list feeds
Switch Access scanning and the gaze overlay. If the native tree is missing
(canvas-heavy programs, legacy apps), enable **Add local OCR text** in the
App Controls page: Tesseract reads the screenshot on this machine, and each
recognised word becomes a target clicked at its screen coordinates through the
same executor (safety, dry run, verification and undo included).

### Use case UC-01 — writing a seminar paper without hands

**Actor:** a student with limited fine motor control. **Goal:** open course
materials, read a passage, type an answer — without mouse or keyboard.

1. Start Eye + Voice + Reader. The eye tracker uses the saved 5-point calibration.
2. Dwell 900 ms on the browser tile → AppBridge launches it.
3. Say `otvori skriptu` → AppBridge resolves the name against the live inventory.
4. Say `skroluj dole`; look at a paragraph; Reader announces it via TTS.
5. Say `napiši Zdravo, profesore…` → ActionExecutor types into the focused window.
6. Say `vrati` (Alt+Z) to undo any mistaken action; Alt+Shift+X stops everything.

### Use case UC-02 — using *any* application's own tools

**Actor:** the same student. **Goal:** use all tools inside an unfamiliar app.

1. Open any program from the inventory.
2. AppControl reads its control tree and shows a searchable, progressive list
   (8 controls at first, **Show more** for the rest).
3. The user says `klikni <naziv dugmeta>` or switches to it with Space.
4. ActionExecutor invokes the control via UIA `InvokePattern`, AT-SPI
   `doAction`, AX `Press` or a Qt/OCR fallback.
5. After the action the focused element is re-read and confirmed aloud; the
   action is recorded in **History & evaluation** for a single Undo.

Because step 2 reads the *actual* UI, there is no per-app profile to maintain.

### Use case UC-03 — degraded operation

| Failure | Still works |
| --- | --- |
| Camera disconnected | Voice, Reader, Switch, AppBridge, AppControl |
| Vosk model missing | Eye, Reader, Switch, AppBridge, AppControl |
| Native UIA/AX/AT-SPI unavailable | Voice, Eye, Switch + Qt/OCR fallback |
| Global hotkeys blocked | In-app buttons and hotkeys still work |
| All modules stopped | History, evaluation and configuration remain usable |

### Sequence diagram (one spoken command)

```mermaid
sequenceDiagram
    participant U as User
    participant V as VoiceControl
    participant B as EventBus
    participant X as ActionExecutor
    participant A as Active application
    participant R as ScreenReader

    U->>V: "klikni Sačuvaj"
    V->>B: voice.command
    B->>X: ui.invoke {name: Sačuvaj}
    X->>B: safety.confirm (if destructive)
    X->>A: InvokePattern / doAction / AX Press
    X->>A: describe_focused() (verification)
    X->>B: action.executed + history.changed
    B->>R: reader.say {text: "Sačuvaj, confirmed"}
```

---

## Safety, evaluation and accessibility of the dashboard itself

* **Emergency stop:** `Alt+Shift+X` (red button on Overview) stops every module
  and locks further input injection. **Unlock input** restores it.
* **Confirmation:** phrases such as `izbriši`, `delete`, `formatiraj`,
  `zatvori bez snimanja` require a second explicit confirmation.
* **Dry run:** enabled once in Settings — actions from *every* module are
  reported but never executed. Ideal for a classroom demo.
* **Undo/redo:** one shared history across Voice, Eye and Switch (`Alt+Z`).
* **Progressive disclosure:** only 8 controls are shown initially so the user
  is not overwhelmed by a 200-element accessibility tree.
* **First-run wizard:** five short steps; can be re-opened from Settings.
* **Accessibility:** the dashboard follows the same rules it enforces on other
  apps. Every control has an accessible name and a buddy label, tab order inside
  forms follows the visual rows, a yellow focus ring is always visible, and
  `Alt+1…0` / `Alt+Shift+1…0` / `Ctrl+Tab` switch pages (see `docs/HOTKEYS.md`).
  Page changes are announced through `reader.say` unless focus mode is on.
  Also includes a high-contrast theme, 80–200 % UI scaling and multi-monitor
  gaze mapping (`primary` or `virtual`).
* **Evaluation:** the History & evaluation page records task completion time,
  error count and the voice/gaze/switch input mix. Data never leaves the PC.
* **Context profiles:** **Application Bridge → Save profile for focused app**
  stores the current module settings for that program in
  `assets/context_profiles.json`. The next time the window is focused they are
  reapplied automatically. **Privacy & consent → Who is using this computer?**
  does the same per person in `assets/user_profiles.json`; switching a person
  restores their settings but never enables a device. The same page can store an
  optional face signature for that person (`assets/face_profiles.json`) and
  select it on startup; both camera consent and the face opt-in are required,
  and recognition only publishes `user.switch`. Hands-free control:
  `prebaci na profil <ime>`, `sačuvaj profil <ime>`, `obriši profil <ime>`,
  `koristi govorni most <auto|nvda|orca|lokalno>` and `koji glas`, plus
  `Alt+Shift+K` (next person) and `Alt+Shift+V` (cycle voice mode). Both paths
  go through the same bus topic and persist to `config.json`.
* **Plugin hot-reload:** **System health → Reload plugins** discovers adapters
  installed after startup (setuptools entry points) without restarting or
  interrupting a running camera/speech stream.
* **Power saving:** with *Pause camera and speech when idle* enabled in Settings,
  Eye Tracking and Voice Control are stopped after the configured idle timeout
  and restored only if the dashboard paused them itself.
* **Hands-free wake word:** *Activate by wake word* in the Voice Control panel
  arms the recogniser with `hey dashboard` (or your own phrase) using a second
  Vosk grammar on the same model; commands with arguments keep working and
  nothing is sent online.
* **Input arbitration:** the same action from two different channels inside
  `general.input_cooldown_ms` (250 ms by default) is suppressed once, so gaze
  dwell plus a voice command cannot click twice. Same-channel repeats are kept.
* **System tray:** optional *Minimize to system tray instead of quitting* with
  Open / Stop all / Quit actions; gracefully disabled when no tray exists.
* **Stronger verification and undo:** verification now requires an observable
  focus/value change when a native UI tree is available, and undo also covers
  click/invoke focus restoration and person-profile switches.
* **Modal focus:** Settings and the first-run wizard return keyboard focus to
  the control that opened them, including Cancel/Escape (WCAG 2.1).
* **Multilingual commands:** built-in phrases cover Bosnian/Croatian/Serbian,
  English and basic German, French and Spanish; additional synonyms can be
  added in `config.json` (`modules.voice.commands`) without touching code.
* **Privacy:** Vosk STT, OCR and TTS are local. No camera frames or transcripts
  are uploaded anywhere.

## Installation / packaging

```bash
pip install -e .                 # console script: accessibility-dashboard
pip install -e ".[dev]"          # + pytest
python -m build                  # wheel + sdist for distribution
```

External adapters are loaded from the `accessibility_dashboard.modules`
entry-point group; see `pyproject.toml` for a commented example.

## Future work (explicitly out of scope for the current version)

* Training a custom OCR model for canvas-only applications (we ship stock
  Tesseract language packs only).
* Eye-tracking session profiles saved per lighting condition.
* A plugin marketplace for community-contributed command synonyms.
* Optional cloud sync of settings (currently deliberately local-only).

## Licence

This project is released under the **GNU General Public License v3.0 or later**
— see [LICENSE](LICENSE). GPL-3.0 is required because the dashboard links
against PyQt6, which is distributed under the GPLv3 (or a paid commercial
licence from Riverbank). If you need to ship a closed-source build, obtain a
commercial PyQt licence first.

Upstream concepts come from NVDA, Orca, Talon Voice, MediaPipe, Vosk and
Chrome OS Switch Access. This repository contains an original adapter
architecture; all trademarks belong to their respective owners.


## Optional integrations added in the Windows hardening pass

- **OpenDyslexic font selection:** Settings can select `OpenDyslexic` when the
  font is installed in Windows. The font is not bundled; users can install it
  separately from the OpenDyslexic project. If it is absent, Qt uses its normal
  font fallback.
- **PDF OCR:** `python tools/ocr_pdf.py input.pdf output-searchable.pdf
  --languages bos+hrv+srp_latn+eng` creates a searchable copy through a locally
  installed OCRmyPDF/Tesseract stack. The source PDF is never overwritten.
  This adds a text layer; it does not reconstruct semantic headings, tables,
  reading order or PDF/UA structure.
- **Windows application discovery:** Start Menu shortcuts and App Paths are
  preferred. Uninstall registry entries are only launch candidates when
  `DisplayIcon` resolves to an existing executable; `InstallLocation` is never
  treated as an executable command. Discovery is best-effort and does not
  guarantee enumeration of every MSIX/Store, portable or per-user application.
- **Windows foreground switching:** The bridge now reports when Windows
  refuses a foreground activation instead of claiming success.

### Optional PDF OCR setup on Windows

Install OCRmyPDF and its required OCR dependencies separately. The current
OCRmyPDF Windows guide recommends 64-bit Tesseract and installing OCRmyPDF with
`uv tool install ocrmypdf`. Ghostscript is optional for many operations but
still needed for some PDF/A conversion paths. See the official
[OCRmyPDF Windows installation guide](https://ocrmypdf.readthedocs.io/en/stable/installation.html).

Example:

```powershell
python tools/ocr_pdf.py "C:\Scans\letter.pdf" "C:\Scans\letter-searchable.pdf" --languages bos+hrv+srp_latn+eng
```

### Windows environment check

Run `python tools/doctor.py` before starting the dashboard. It reports required
Python packages, optional native dependencies, model files and platform
capabilities without opening the camera or microphone.

The supplied GitHub URL list was inventoried in `docs/GITHUB_REPOSITORY_TRIAGE.csv` (189 unique repository names). The CSV distinguishes individually triaged high-relevance repositories from owner-group-level triage and repositories not individually audited.
