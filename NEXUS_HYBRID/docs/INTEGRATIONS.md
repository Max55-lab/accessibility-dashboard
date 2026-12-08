# Integration notes (Windows / macOS / Linux)

SIDRO HYBRID is one desktop app. The user-provided repository list is credited in
`docs/CREDITS.md`; this file records what is **actually wired into the code**, what is an
**optional external tool**, and what is **only a reference**.

## Built into the app (no external download)

| Capability | Code |
| :--- | :--- |
| Hover-to-click with tremor tolerance | `sidro/core/dwell.py`, `ui/dwell_hud.py` |
| Big on-screen keyboard, focus-preserving | `ui/keyboard_overlay.py` |
| Floating navigation keys (Tab, Enter, arrows) | `ui/key_bar.py` |
| Single-switch scanning | `core/scanning.py`, `ui/scan_overlay.py` |
| Voice command parsing | `core/voice.py` |
| Microphone capture | `ui/audio_recorder.py` (QtMultimedia) |
| Gaze / head-tracker bridge (local TCP JSON) | `core/gaze.py` |
| Installed-app discovery and launch | `core/apps.py` |
| Window list and switching | `platforms/windows.py` (UIA); other adapters return empty |
| Screen reading of the focused app's controls | `platforms/{windows,macos,linux}.py` |
| Local text-to-speech | `core/speech.py` (pyttsx3) |
| Profiles, display preferences, safety lock | `core/profiles.py`, `core/actions.py` |

## Optional external tools (detected, never auto-installed)

Detected in `core/tools_registry.py`; listed on the **External tools** page.

| Tool | Used for | Notes |
| :--- | :--- | :--- |
| Tesseract OCR | OCR image → spoken text | `tesseract <img> stdout` |
| OCRmyPDF + Ghostscript | OCR scanned PDFs | `ocrmypdf --skip-text` |
| whisper.cpp | Offline voice commands | Needs `models/ggml-base.en.bin` |
| OpenAI Whisper (Python) | Offline voice commands | `pip install openai-whisper` |
| NVDA | Full screen reader alongside SIDRO | Windows |
| Lighthouse / axe-core | Web accessibility audit | Run from their own tools |
| OpenDyslexic | Dyslexia-friendly UI font | Detected in the system font path |
| FocusWriter | Distraction-free writing | Launched separately |
| PowerToys / AutoHotkey | Key remapping, automation | Windows |
| Karabiner-Elements / keyd | Key remapping | macOS / Linux |
| Solaar | Logitech device tuning | Linux |
| Coqui TTS | Better offline voice | Optional module |
| OpenCV | Backend for future camera tracking | Optional module |
| Stylus | Per-site browser restyling | Browser extension |

## Reference only (not embedded)

* **W3C ARIA Authoring Practices**, **Accessibility Insights**, **axe-core**: guidance and
  audit rules used when designing this UI's keyboard behaviour and labelling.
* **NVDA / VoiceOver / Orca**: interoperability target; SIDRO deliberately does not
  duplicate a full screen reader.
* **Pupil Labs / OpenBCI / InputMapper / OpenFace / OpenCV camera demos**: hardware and
  research ecosystems. SIDRO talks to them through the local gaze bridge instead of
  embedding their source.
* **Firefox, OpenRA, LibreOffice, Flatpak, Sway, mako, Qubes, Tails, linux-sunxi**: not
  part of an accessibility shell; credited only.

## Why not "just include" every repository

The list mixes desktop apps, browser engines, game engines, EEG hardware firmware, eye
tracker drivers, C# input mappers and Linux distributions. Vendoring them would multiply
the install size, licenses and failure modes without making the laptop easier to use. The
app therefore integrates at the **edges**: optional binaries, the OS accessibility APIs,
and a documented local protocol for pointing hardware.

## Safety rules kept

* Nothing is installed, downloaded or run without a click from the user.
* Audio stays in a temporary WAV file until it is transcribed.
* No account, telemetry or cloud speech: the only voice engines are local
  (whisper.cpp or openai-whisper), so recordings never leave the computer.
