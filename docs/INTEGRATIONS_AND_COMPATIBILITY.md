# Integrations and compatibility boundaries

## Implemented in this codebase

| Integration | Implementation | Status |
|---|---|---|
| W3C ARIA APG ideas | Qt accessible names, focus order, keyboard operation | Existing native-UI implementation; ARIA itself is for web content |
| OpenDyslexic | Optional Qt application font family setting | Implemented; font must be installed separately |
| Tesseract | Existing local screenshot OCR engine | Implemented; binary, Python wrapper and language packs are optional |
| OCRmyPDF | `core/pdf_ocr.py` and `tools/ocr_pdf.py` | Implemented as a local command wrapper; external OCRmyPDF stack required |
| NVDA | Existing external speech delegation and Windows UI Automation concepts | Partial integration; does not embed or replace NVDA |
| OpenCV / MediaPipe | Existing webcam gaze tracking | Implemented in code; camera, compatible wheel/model and hardware still require device validation |
| Whisper.cpp | Candidate for multilingual offline speech | Not yet wired into live audio; requires a separately installed CLI/model and an explicit streaming adapter |
| axe-core / Lighthouse / Accessibility Insights | Web accessibility test engines | Not embedded: the current app is a native PyQt desktop GUI, not a web app |
| Karabiner-Elements | macOS keyboard remapping | Not embedded: macOS-specific system tool |
| keyd | Linux input remapping | Not embedded: Linux-specific system service |
| AutoHotkey | Windows automation runtime | Not embedded: separate GPL-2.0 application; do not inject global macros into the core without a permission/rollback design |
| PowerToys | Windows utilities | Not embedded: separate Microsoft utility suite; avoid duplicating OS-level features |
| OpenBCI | EEG data acquisition | Not embedded: requires supported OpenBCI hardware and is not a generic webcam/keyboard alternative |
| Pupil Labs | Dedicated eye-tracking ecosystem | Not embedded: some repositories require Pupil hardware, SDKs and separate platform dependencies |
| InputMapper / ViGEm / ScpToolkit | Virtual game-controller drivers | Excluded from core: kernel/virtual-device drivers create system-wide compatibility and maintenance risks |
| Flatpak / Sway / Mako / GNOME Tweaks | Linux packaging/window manager/desktop utilities | Not embedded: system-level Linux components |
| OpenRA / Firefox / LibreOffice | Full end-user applications | Not embedded: these are products, not reusable accessibility modules |

## Why the list is not copied wholesale

A public repository being open source does not make its code portable to every OS or suitable for embedding. This project is GPL-3.0-or-later; every vendored dependency, model, font, binary and copied source file still needs its own license and attribution review. This pass uses small original adapters around optional installed tools and does not copy source trees or binaries from the listed repositories.

## Windows-specific known boundaries

- UI Automation only exposes the accessibility information supplied by the target app. Some games, canvas surfaces, elevated apps, secure desktops and custom-rendered controls may not expose usable controls.
- Windows can refuse `SetForegroundWindow` due to foreground activation policy; the bridge now reports that result.
- Start Menu and App Paths discovery are best-effort, not a guarantee that every installed Store/MSIX/portable app will appear.
- Global keyboard/mouse injection can be blocked by integrity-level differences, secure desktop, protected applications or OS policy. Do not disable Windows security features to work around those limits.
- Camera and microphone remain opt-in and should show an active indicator. A webcam gaze estimator is not a replacement for a dedicated eye tracker in all lighting/device conditions.
- OpenDyslexic is an optional reading preference, not a medical treatment or guaranteed improvement for every reader.
- OCR text is not a semantically tagged document. Users may still need a native screen reader or a properly tagged source document.

## Adaptive profile and capability engine (2026-12-05 increment)

- `core/adaptive/` now validates versioned profiles, tracks explicit capability/permission states, evaluates manual/guided/context recommendations, applies approved settings through `module.configure`, and records rollback snapshots.
- `ui/adaptive_panel.py` exposes capability state, profile JSON preview, approval and rollback.
- Applying a profile does **not** start a module or open a camera/microphone. Sensor use remains subject to existing Privacy & consent controls.
- Runtime platform probing does not request permissions. A fallback to the dashboard's own Qt widgets is reported as degraded and is not described as cross-application access.
- Browser DOM accessibility testing remains a separate WebExtension workstream; ARIA APG, axe-core, Lighthouse and Accessibility Insights are web tools, not native Qt accessibility APIs.
