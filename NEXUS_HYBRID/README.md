# NEXUS HYBRID

One desktop app for Windows, macOS and Linux that makes a normal laptop usable with less
effort - no eye tracker, switch box or special keyboard required. It adds helpers on top of
the system instead of asking the person to adapt to it.

## Get the app

**Download the Windows build:**[NEXUS HYBRID 1.0.0](https://github.com/Max55-lab/accessibility-dashboard/releases/latest)
- one file, `NEXUS_HYBRID.exe`, nothing to install and no account. The build is unsigned,
so SmartScreen warns the first time: choose **More info → Run anyway**, or compare the
SHA-256 published with the release first.

**macOS and Linux builds** are also published: `NEXUS_HYBRID-macos` and
`NEXUS_HYBRID-linux` (chmod +x, then run; unsigned, so right-click Open on macOS the
first time). macOS and Linux can still be run from source; the steps are further down
this page.

## The seven pages

| Page | What it is for |
| :--- | :--- |
| **Start here** | One tile per helper plus a live status banner and a Stop everything button. |
| **Hands-free input** | Click for me (five hover gestures), big keyboard, navigation keys, one-key scanning, phrase board, voice commands, eye/head-tracker bridge. |
| **Apps & windows** | Every installed app (Windows Start Menu, macOS Applications, Linux .desktop), every open window, read aloud or launch. |
| **Web & browsing** | Type an address or search in your own browser, six quick links, and saved sites you can open with one press. |
| **Read aloud** | Speaks copied text one sentence at a time (next / repeat / previous), reads the app in front, and reads a window you pick with OCR. |
| **Display & comfort** | Profiles, large text, high contrast, calm colours, dyslexia font, focus mode, reduce animation, OS guide. |
| **External tools** | Detects optional programs (OCR, offline speech, screen readers, remappers) and runs OCR actions. |
| **Tutorial & help** | Step-by-step walkthrough, panic lock, log, self-test and credits. |

## What each helper does

* **Click for me** - hover for a set time and a real click happens. Small tremors do not
  restart the timer; a bigger movement cancels. A ring next to the pointer shows progress.
  It disarms after a click and only re-arms when you move, so a resting hand cannot cause a
  click storm. The hover can do a left click, right click, double click, drag (button held
  down on one hover, released on the next) or scroll up/down.
* **Big keyboard** - 51 large keys typed into the app you were already using; the keyboard
  never takes focus. Shift, Tab, Enter, Space, Backspace, Escape and arrows included.
* **Navigation keys** - a floating, non-focus-stealing bar with Tab, Shift+Tab, Enter,
  Space, Escape and arrows for any program that is hard to click.
* **One-key scanning** - a full-screen grid that walks itself; Space/Enter picks, arrows
  move by hand, Escape cancels, and each choice is announced to a screen reader. Pick
  **Scan the app in front** and the same grid walks the buttons of the last app you were in
  (Word's Save, a browser's Back); the press goes through the system accessibility API, so
  the grid can close before it lands.
* **Phrase board** - one press types a whole sentence ("Yes", "I need a break", ...) into the
  app you were using. Add your own phrases; the same wording works as a spoken voice phrase.
* **Voice commands** - press, speak, release, or press F10. Commands: `open <app>`,
  `read this`, `click`, `scroll up/down`, `tab`, `back tab`, `enter`, `space`, `escape`,
  `type <words>`, `keyboard`, `scan`, `stop`, plus your own phrases. `lock` must be said twice
  within 12 seconds before it runs. Needs an optional speech engine, listed under External tools.
* **Eye / head tracker** - a local TCP bridge. Any tracker program or script sends
  `{"x": 0.5, "y": 0.4}` (0..1 of the screen; add `"px": true` for pixels) as JSON lines to
  `127.0.0.1:8777`. With Click for me on, looking at a spot and waiting clicks it.
* **Read aloud** - local text-to-speech sentence by sentence, with next, repeat and previous,
  so a long page never runs past you. Also reads the controls of the app in front and, with
  Tesseract installed, reads one window you pick from a list - never the whole screen, and
  never NEXUS's own windows. Works with NVDA/VoiceOver/Orca rather than replacing them.
* **Sound cues** - a short beep when a helper turns on or off, when a dwell click lands and
  when the self-test finishes. Optional, in Display & comfort.

## Running it

### Windows

```bat
RUN_NEXUS_HYBRID_WINDOWS.bat
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-linux.txt   # or requirements-macos.txt
python app.py
```

### Permissions

* **Windows:** nothing extra for hovering clicks, keys or global function keys.
* **macOS:** allow *Accessibility* **and** *Input Monitoring* for Python in System Settings
  -> Privacy & Security. Without them the app runs but clicking and global keys stay off.
* **Linux:** X11 works. Under Wayland, global pointer capture is restricted, so hover-click
  and global keys may not work; the app reports this instead of failing silently.

### Global keys (optional, on by default)

| Key | Action |
| :--- | :--- |
| F6 | Read the copied text aloud |
| F7 | Start one-key scanning |
| F8 | Open the big keyboard |
| F9 | Stop everything |
| F10 | Start a voice command (one switch is enough) |

### Starting options

```bash
python app.py                # normal start, uses your saved settings
python app.py --safe-mode    # factory settings, no global keys, nothing started automatically
python app.py --self-test    # prints what this computer is ready for, then exits
```

Only one copy runs at a time; a second start offers the window that is already open instead
of starting a second dwell helper on the same pointer.

The same self-test is on the **Tutorial & help** page. It checks Python, Qt, the settings
folder, the platform accessibility adapter, the spoken voice, pointer/key sending, the
microphone and the optional speech engine. It only looks - nothing is installed or started.

### Building a standalone app (optional)

```bash
python -m pip install pyinstaller
python -m PyInstaller NEXUS_HYBRID.spec
```

The result is one file, `dist/NEXUS_HYBRID.exe` (or `dist/NEXUS_HYBRID` elsewhere). Build
on the system you want to ship: PyInstaller does not cross-compile, the first start unpacks
itself for a few seconds, and the build is unsigned unless you sign it yourself.

## Using an eye or head tracker

1. Open **Hands-free input**, set the port, press **Start gaze bridge**.
2. Point your tracker software at `127.0.0.1:8777` and send one JSON object per line:
   `{"x": 0.5, "y": 0.4}` (normalised) or `{"x": 960, "y": 540, "px": true}`.
3. Turn on **Click for me** to dwell-click where the gaze rests. Normalised coordinates cover
   every monitor, so a second screen is not out of reach.

Any device that can print coordinates works: Pupil Labs via a small bridge script, a Tobii
bridge, a head mouse, or a custom EyeWrite-style sender.

## Optional external tools

Detected, never installed automatically:

Tesseract OCR, OCRmyPDF, Ghostscript, whisper.cpp, OpenAI Whisper, Coqui TTS, NVDA, Lighthouse, axe-core, OpenCV, PowerToys, AutoHotkey, Karabiner-Elements,
keyd, Solaar, FocusWriter, OpenDyslexic, Stylus.

Details and the licensing/why list: `docs/INTEGRATIONS.md`.

## Limits (honest)

* Not a replacement for NVDA, JAWS, VoiceOver or Orca; use them together.
* "Read the app in front" only sees controls another app exposes to the OS accessibility
  API. Many apps expose little or nothing. Scanning another app's buttons uses the same
  route, so it too stops at apps that hide their controls; it is implemented on Windows
  (UI Automation) and refuses cleanly elsewhere.
* Built-in camera eye tracking is **not** implemented; the gaze bridge expects a tracker
  program. Camera tracking would need OpenCV/OpenFace and calibration, and is not shipped.
* Window switching uses each system's own accessibility API: UI Automation on Windows,
  AX + CoreGraphics on macOS, AT-SPI on Linux. Linux falls back to `wmctrl` when a toolkit
  exposes no raise action, and some Wayland desktops refuse these requests.
* Window reading photographs only the window you pick and runs Tesseract on it, so it misses
  text that is scrolled out of view, and needs Tesseract installed. NEXUS's own windows are
  never offered in that list.
* The packaged build is unsigned: Windows SmartScreen and macOS Gatekeeper will warn about
  it until someone signs it.
* Voice commands use an external speech engine when one is installed; without one, F10 opens an
  on-screen command keypad that works with a single switch and is announced by the self-test.
* Nothing is uploaded, installed or run without a click. Audio is a temporary WAV.

## Development

```bash
python -m py_compile app.py nexus_hybrid/core/*.py nexus_hybrid/platforms/*.py \\
    nexus_hybrid/ui/*.py nexus_hybrid/ui/pages/*.py nexus_hybrid/ui/mixins/*.py
python -m pytest -q
```

Structure:

* `nexus_hybrid/core/` - pure logic: dwell and its gestures, scanning, voice parsing and
  confirmation, phrases, reading, web addresses, gaze bridge and virtual desktop, apps,
  tool registry, profiles, speech, feedback, diagnostics, single instance, launchers.
* `nexus_hybrid/platforms/` - OS accessibility adapters and window switching.
* `nexus_hybrid/ui/main_window.py` - the shell: window, sidebar, signals, close.
* `nexus_hybrid/ui/pages/` - one module per page, in sidebar order (`PAGE_BUILDERS`).
* `nexus_hybrid/ui/mixins/` - the window's behaviour, one area per module (dwell,
  scanning, voice, gaze, apps, reading, phrases, feedback, health, tools, settings, safety,
  status, keyboard).
* `.github/workflows/ci.yml` - runs the compile step and the test suite on Windows, macOS and
  Linux with an offscreen Qt platform.
* `nexus_hybrid/ui/widgets.py` - shared styles and the page/tile/button helpers.
* `nexus_hybrid/ui/` (other files) - dwell HUD, keyboard, key bar, scanning overlay,
  recorder, pointer/hotkey wrapper, icon and animation.

## Credits

See `docs/CREDITS.md` and the in-app **Tutorial & help** page. The user stated that the
owners of the referenced projects were contacted and permission was granted to
use/reference them.
