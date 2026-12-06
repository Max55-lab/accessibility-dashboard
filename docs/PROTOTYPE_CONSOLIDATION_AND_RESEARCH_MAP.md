# NEXUS ACCESS — Prototype consolidation and research implementation map

**Prepared:** 2026-12-05  
**Working source:** `My_Program_2026-12-05` plus the Windows hardening changes in this package.  
**Research basis:** User-provided `NEXUS-ACCESS-Specification-v1.0` (requirements, architecture, adaptive engine, platform adapters, privacy/security, tests and roadmap).

## 1. Source-of-truth decision

Do not merge the archives by copying every folder into one application. They contain duplicate revisions, competing desktop entry points and different Qt bindings. Use one desktop core and keep mobile clients native.

| Uploaded source | What it contributes | Decision |
|---|---|---|
| `NEXUS_ACCESS_Universal_Starter.zip` | Earliest small Tkinter starter | Historical reference only |
| `NEXUS_ACCESS_Universal.zip` | Expanded Tkinter desktop + Android scaffolding | Historical reference; do not keep as a competing desktop entry point |
| `NEXUS_ACCESS_Universal (1).zip` | Later Tkinter/Android iteration | Historical reference; selectively retain useful UX ideas |
| `NEXUS_ACCESS_Universal (1)(1).zip` | Another Windows + Android starter revision | Historical reference; compare-only |
| `NEXUS_ACCESS_Universal (2).zip` / `NEXUS_ACCESS_Universal (2)(1).zip` | Android/iOS starter revision | Keep as native-client reference |
| `NEXUS_ACCESS_Mobile_Android_iOS.zip` / `(1).zip` | Same 25-file mobile archive as Universal (2) | Duplicate; do not merge twice |
| `NEXUS_ACCESS_CrossPlatform_Desktop.zip` | Separate PySide6 prototype and platform integration ideas | Reference only; do not mix PySide6 with the PyQt6 application process |
| `modular-accessibility-dashboard-main.zip` | GitHub modular PyQt6 source snapshot | Preserve as upstream/reference baseline |
| `My_Program_2026-12-05.zip` | Later local desktop snapshot, models, tests and changes | Primary desktop/core source of truth |
| `NEXUS-ACCESS-Specification-v1.0.zip` | Product requirements and target architecture | Implementation contract; copied under `docs/specification/` |

The earlier archive audit found 105 shared source paths between the GitHub snapshot and `My_Program`, 86 identical files, 19 changed shared files, 19 additional local files and no GitHub-only paths. The mobile archive pair is byte-identical. The separate PySide6 desktop prototype must not be merged wholesale into the PyQt6 application.

## 2. What is retained as the strongest implementation

- PyQt6 desktop shell, module registry and EventBus.
- `ModuleManager`, `ModuleBase`, `ActionExecutor`, `SafetyGuard`, `ActionHistory`, `InputArbitrator` and `PrivacyManager`.
- Existing voice, screen-reader, switch, eye/gaze, OCR, app-discovery and app-control modules.
- Windows UI Automation, Linux AT-SPI and macOS AX backend implementations, with lazy optional imports.
- Per-person and per-application profiles, local routines, audit/history and privacy controls.
- Existing tests and the later local bug-fix changes.
- Kotlin Android and SwiftUI iOS as separate native clients; neither is replaced by the desktop Python UI.

## 3. This implementation increment

The first implementation slice from the specification is the adaptive capability/profile foundation:

- `core/adaptive/capabilities.py`: explicit capability states (`available`, `unavailable`, `permission_required`, `unsupported`, `degraded`, `not_tested`) and permission-aware usability checks.
- `core/adaptive/profiles.py`: versioned profile validation, bounded JSON values, unique capability lists, and rejection of credential-like keys.
- `core/adaptive/engine.py`: deterministic manual/guided/context evaluation, explicit temporary override precedence, risk/approval gates, capability blocking, and local rollback snapshots.
- `ui/adaptive_panel.py`: visible capability table, profile preview, approval before applying changes and rollback.
- `main.py`: service registration and non-invasive platform/camera/microphone status synchronization.

Critical invariant: profile evaluation and application only configure settings. They never start a module, open a camera/microphone, request OS permissions or bypass OS authorization. Sensor capabilities remain untested until a real module session validates them. The camera/microphone indicators are connected to runtime state.

## 4. Platform strategy: useful without specialist hardware

The primary interaction path should use equipment already present on an ordinary computer:

1. Keyboard and ordinary mouse/touchpad with remappable in-app commands.
2. Existing OS screen readers and accessibility APIs.
3. Built-in microphone for optional voice control, after explicit consent.
4. Built-in webcam for optional gaze/dwell control, after explicit consent and calibration.
5. OCR as a clearly labelled fallback when a target exposes no usable accessibility tree.

A webcam gaze path is optional and will not work reliably on every camera, lighting condition or user. Keyboard, switch-by-key, native screen-reader and standard pointing-device paths must remain available independently. No extra eye tracker, EEG headset or virtual controller is required for the core use case.

### OS-specific truth

- **Windows:** UI Automation and Windows settings integration. UIA does not expose every custom-rendered control, secure desktop or protected surface.
- **macOS:** Accessibility API/AX and Apple accessibility hand-offs. TCC permissions remain user-controlled; no bypass.
- **Linux:** AT-SPI/Orca integration. Support depends on desktop environment, toolkit, session and X11/Wayland restrictions.
- **Browsers:** native OS accessibility trees can read exposed browser chrome/content, but reliable webpage DOM semantics and site-specific adaptation need a separate WebExtension/browser companion. There is no single unrestricted extension API that covers every browser and every page.

## 5. GitHub research triage — implementation decisions

### Existing or already wrapped

| Repository / project | NEXUS use | Current decision/status |
|---|---|---|
| W3C ARIA Authoring Practices | Keyboard patterns, roles, focus and interaction guidance | Apply concepts to native Qt UI; ARIA itself belongs to web content |
| OpenCV / MediaPipe | Generic webcam gaze path | Existing implementation; device/runtime validation still required |
| Tesseract | Local OCR | Existing optional engine; language data and target testing required |
| OCRmyPDF | Searchable text layer for scanned PDFs | Local CLI wrapper implemented; does not create semantic tags |
| OpenDyslexic | Optional reading font | UI setting exists; font is not bundled |
| NVDA | Windows reader interoperability | Partial UIA/external speech integration; do not clone or replace NVDA |

### Next high-value integrations

| Project | Planned integration | Reason / boundary |
|---|---|---|
| `whisper.cpp` | Optional local speech backend behind a common SpeechProvider interface | Strong offline/multilingual candidate; add streaming worker, model manager, language tests and explicit microphone consent before replacing or supplementing Vosk |
| `axe-core` | Browser companion accessibility scan | Inspects webpage DOM; report issues and affected controls, do not claim it automatically fixes arbitrary websites |
| Lighthouse | Optional browser/page audit report | Web performance/accessibility audit, not a desktop control backend |
| Accessibility Insights Web | Guided web audit workflow | Web-only companion; not embedded in native PyQt widgets |
| ARIA APG examples | Browser companion remediation guidance | Provide suggested keyboard/focus patterns and explain site-specific limitations |
| Stylus | Optional user-controlled stylesheet profile export/integration | Useful for per-site presentation, but separate extension, explicit per-site permissions and user-controlled CSS; do not inject styles into all sites by default |
| OpenVINO | Optional acceleration provider | Only add after a measured model use case and benchmark on supported Intel hardware |
| Coqui TTS | Optional local TTS provider | Defer until model compatibility, language quality and licensing are tested |
| OpenFace / selected Pupil Labs components | Optional experimental gaze provider | Keep webcam MediaPipe baseline; many Pupil repositories target dedicated hardware/SDKs and must be assessed individually |

### Keep separate or exclude from the core

- **Karabiner-Elements** is macOS-specific; **keyd** is Linux-specific. Use platform adapters and documented native settings, not a cross-OS bundled remapper.
- **PowerToys** complements Windows and should remain a separate product.
- **AutoHotkey** is a separate automation runtime; do not execute global macros from the core without a dedicated permission, conflict and rollback design.
- **Flatpak, Sway, Mako, GNOME Tweaks** are Linux system components, not portable accessibility libraries.
- **FocusWriter** and **Firefox/LibreOffice/OpenRA** are end-user applications, not libraries to embed.
- **OpenBCI** requires dedicated EEG hardware and is outside the no-special-equipment core path.
- **InputMapper/ViGEm/ScpToolkit** involve controller and virtual-device driver stacks; exclude from the accessibility core due to driver, compatibility and security risks.
- **GhostPDL** is not needed for the current PDF OCR workflow; do not bundle a large rendering toolchain without a concrete requirement.
- **SpeechRecognition** overlaps the current Vosk/sounddevice path. Prefer a backend abstraction rather than stacking multiple overlapping recognition frameworks.
- **Bark/OpenCLIP** add large model/runtime cost without a validated P0 user workflow; defer.

The supplied list contains repeated URLs and repository families. A repository URL or release tag is not evidence that its source was compiled, tested or safely integrated. Keep the repository triage ledger and review each dependency's license, model/data terms, platform support and security posture before vendoring or redistributing it.

## 6. Remaining requirements and order

1. Add typed action/capability contracts and input arbitration tests for simultaneous voice/gaze/switch requests.
2. Implement browser WebExtension + local bridge with explicit per-site permission, axe-core scans, ARIA guidance and a safe, opt-in stylesheet workflow.
3. Add a streaming `whisper.cpp` backend with local model download/checksum/cleanup and BCS language test set.
4. Improve document reading: OCR confidence, language selection, tagged-PDF detection and screen-reader hand-off.
5. Add persistent captions/visual alerts and cognitive guided workflows.
6. Complete Android AccessibilityService integration and iOS native companion separately.
7. Validate each OS, desktop environment and target app on physical hardware; co-design with disabled users.

## 7. Evidence and limits

This source package was statically compiled and its non-Qt test selection was executed in a Linux Python 3.13 sandbox. PyQt6 is not installed in that sandbox, so Qt-dependent test collection and GUI tests remain blocked. No physical Windows/macOS/Linux GUI, browser extension, camera, microphone, Android device or iOS device was tested by this increment. Do not describe the project as fully cross-platform or production-certified until those release gates pass.
