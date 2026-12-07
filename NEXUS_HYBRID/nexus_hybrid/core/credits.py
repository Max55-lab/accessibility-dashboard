from __future__ import annotations

# Curated credits for projects referenced by the user.
# The user stated they contacted owners and have permission to use/reference these projects.
# This file is shown in-app (Credits) and kept in docs/CREDITS.md.

CREDITS = [
    # Accessibility standards / auditing (Win/Mac/Linux)
    {"name": "W3C ARIA Authoring Practices (APG)", "url": "https://github.com/w3c/aria-practices", "release": "apg-1.2r1", "platforms": "Web/Win/Mac/Linux", "use": "Accessibility patterns/reference for UI semantics and keyboard behavior."},
    {"name": "Google Lighthouse", "url": "https://github.com/GoogleChrome/lighthouse", "release": "v13.7.0", "platforms": "Win/Mac/Linux", "use": "Accessibility/performance audit reference; optional external audit workflow."},
    {"name": "Deque axe-core", "url": "https://github.com/dequelabs/axe-core", "release": "v4.14.1", "platforms": "Web/Win/Mac/Linux", "use": "Accessibility rules engine reference for audits."},
    {"name": "Microsoft Accessibility Insights for Web", "url": "https://github.com/microsoft/accessibility-insights-web", "release": "web@2.49.0", "platforms": "Win/Mac/Linux", "use": "Accessibility testing workflow/reference."},

    # Reading / dyslexia / focus
    {"name": "OpenDyslexic", "url": "https://github.com/antijingoist/opendyslexic", "release": "", "platforms": "Win/Mac/Linux", "use": "Dyslexia-friendly font reference; UI font/readability option."},
    {"name": "FocusWriter", "url": "https://github.com/gottcode/focuswriter", "release": "v1.9.1", "platforms": "Win/Mac/Linux", "use": "Distraction-free writing/focus UX reference."},
    {"name": "Stylus", "url": "https://github.com/openstyles/stylus", "release": "v2.4.19", "platforms": "Browser/Win/Mac/Linux", "use": "User-style accessibility customization reference."},

    # OCR / documents
    {"name": "Tesseract OCR", "url": "https://github.com/tesseract-ocr/tesseract", "release": "5.5.5", "platforms": "Win/Mac/Linux", "use": "OCR engine integration for reading text from images/screenshots."},
    {"name": "OCRmyPDF", "url": "https://github.com/ocrmypdf/OCRmyPDF", "release": "v17.15.0", "platforms": "Win/Mac/Linux", "use": "PDF OCR workflow reference/integration."},
    {"name": "Ghostscript/GhostPDL", "url": "https://github.com/ArtifexSoftware/ghostpdl", "release": "", "platforms": "Win/Mac/Linux", "use": "PDF/PostScript rendering backend reference for document accessibility workflows."},

    # Speech / TTS
    {"name": "OpenAI Whisper", "url": "https://github.com/openai/whisper", "release": "v20250625", "platforms": "Win/Mac/Linux", "use": "Speech-to-text model reference/integration option."},
    {"name": "whisper.cpp", "url": "https://github.com/ggml-org/whisper.cpp", "release": "v1.9.6", "platforms": "Win/Mac/Linux", "use": "Local CPU-friendly Whisper inference option."},
    {"name": "SpeechRecognition (Uberi)", "url": "https://github.com/Uberi/speech_recognition", "release": "3.18.0", "platforms": "Win/Mac/Linux", "use": "Python speech recognition API/backend abstraction reference."},
    {"name": "Coqui TTS", "url": "https://github.com/coqui-ai/TTS", "release": "v0.22.0", "platforms": "Win/Mac/Linux", "use": "Local/neural TTS integration option."},
    {"name": "Suno Bark", "url": "https://github.com/suno-ai/bark", "release": "", "platforms": "Win/Mac/Linux", "use": "Neural TTS/audio generation reference."},

    # Input / automation / remapping
    {"name": "Microsoft PowerToys", "url": "https://github.com/microsoft/PowerToys", "release": "v0.102.3290", "platforms": "Windows", "use": "Windows productivity/accessibility utility reference (Keyboard Manager, etc.)."},
    {"name": "AutoHotkey", "url": "https://github.com/AutoHotkey/AutoHotkey", "release": "v2.0.33", "platforms": "Windows", "use": "Windows automation/hotkey scripting reference."},
    {"name": "NVDA", "url": "https://github.com/nvaccess/nvda", "release": "release-2026.3.2", "platforms": "Windows", "use": "Screen-reader interoperability/reference."},
    {"name": "Karabiner-Elements", "url": "https://github.com/pqrs-org/Karabiner-Elements", "release": "v17.0.0", "platforms": "macOS", "use": "macOS key remapping reference/integration."},
    {"name": "keyd", "url": "https://github.com/rvaiya/keyd", "release": "v2.6.0", "platforms": "Linux", "use": "Linux key remapping reference/integration."},
    {"name": "Input Leap", "url": "https://github.com/input-leap/input-leap", "release": "v3.0.3", "platforms": "Win/Mac/Linux", "use": "Cross-device keyboard/mouse sharing reference."},
    {"name": "Barrier", "url": "https://github.com/debauchee/barrier", "release": "v2.4.0", "platforms": "Win/Mac/Linux", "use": "Cross-device keyboard/mouse sharing reference (legacy lineage)."},
    {"name": "Solaar", "url": "https://github.com/pwr-Solaar/Solaar", "release": "1.1.20", "platforms": "Linux", "use": "Logitech device management/accessibility reference."},

    # Vision / gaze / interaction
    {"name": "OpenCV", "url": "https://github.com/opencv/opencv", "release": "5.1.0", "platforms": "Win/Mac/Linux", "use": "Computer vision primitives for camera/eye-tracking prototypes."},
    {"name": "OpenFace", "url": "https://github.com/TadasBaltrusaitis/OpenFace", "release": "OpenFace_2.2.0", "platforms": "Win/Mac/Linux", "use": "Facial behavior/gaze analysis reference."},

    # Vision / AI / media references (optional desktop integrations)
    {"name": "OpenCLIP (mlfoundations)", "url": "https://github.com/mlfoundations/open_clip", "release": "v4.2.2", "platforms": "Win/Mac/Linux", "use": "Vision-language model reference for future image understanding/accessibility features."},
    {"name": "OpenVINO", "url": "https://github.com/openvinotoolkit/openvino", "release": "2026.5.0", "platforms": "Win/Mac/Linux", "use": "Local inference optimization reference for speech/vision accessibility models."},

    # Desktop ecosystem references (Win/Mac/Linux)
    {"name": "Mozilla Firefox", "url": "https://github.com/mozilla-firefox/firefox", "release": "", "platforms": "Win/Mac/Linux", "use": "Browser accessibility/platform reference."},
    {"name": "Flatpak", "url": "https://github.com/flatpak/flatpak", "release": "1.18.6", "platforms": "Linux", "use": "Linux packaging/distribution reference."},
    {"name": "GNOME Tweaks", "url": "https://github.com/GNOME/gnome-tweaks", "release": "", "platforms": "Linux", "use": "Desktop accessibility/configuration reference."},
    {"name": "Sway", "url": "https://github.com/swaywm/sway", "release": "1.12", "platforms": "Linux", "use": "Wayland compositor accessibility/keyboard workflow reference."},
    {"name": "mako", "url": "https://github.com/emersion/mako", "release": "v1.11.0", "platforms": "Linux", "use": "Wayland notification accessibility reference."},
    {"name": "LibreOffice core", "url": "https://github.com/libreoffice/core", "release": "", "platforms": "Win/Mac/Linux", "use": "Document accessibility/interoperability reference."},

    # Credited by request (ecosystem references; not embedded in this desktop build)
    {"name": "OpenRA", "url": "https://github.com/OpenRA/OpenRA", "release": "release-20250330", "platforms": "Win/Mac/Linux", "use": "Credited by request; accessibility/input inspiration reference (not embedded)."},
    {"name": "OpenBCI GUI", "url": "https://github.com/OpenBCI/OpenBCI_GUI", "release": "v6.0.0-beta.1", "platforms": "Win/Mac/Linux", "use": "Credited by request; BCI assistive interaction reference (optional future integration)."},
    {"name": "OpenBCI ecosystem", "url": "https://github.com/OpenBCI", "release": "", "platforms": "Win/Mac/Linux", "use": "Credited by request (Documentation, DSPFilters, Cyton/Ganglion libs, WiFi, Tutorials, etc.); not embedded."},
    {"name": "Pupil Labs pupil", "url": "https://github.com/pupil-labs/pupil", "release": "v3.5", "platforms": "Win/Mac/Linux", "use": "Credited by request; gaze/eye-tracking reference for future accessibility modules."},
    {"name": "Pupil Labs ecosystem", "url": "https://github.com/pupil-labs", "release": "", "platforms": "Win/Mac/Linux", "use": "Credited by request (Neon/pl-* repos, pyuvc/libuvc, docs, etc.); not embedded."},
    {"name": "InputMapper ecosystem", "url": "https://github.com/InputMapper", "release": "", "platforms": "Windows/desktop", "use": "Credited by request; input mapping/device control reference ecosystem (not embedded)."},
    {"name": "Qubes OS core-admin-client", "url": "https://github.com/QubesOS/qubes-core-admin-client", "release": "", "platforms": "Linux", "use": "Credited by request; security/workflow reference (not embedded)."},
    {"name": "Tails repositories", "url": "https://github.com/Tails?tab=repositories", "release": "", "platforms": "Linux", "use": "Credited by request; privacy-focused workflow reference (not embedded)."},
    {"name": "linux-sunxi", "url": "https://github.com/linux-sunxi/linux-sunxi", "release": "", "platforms": "Linux", "use": "Credited by request; platform reference (not embedded in this Windows/macOS/Linux desktop app)."},
]
