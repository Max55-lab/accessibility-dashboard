# NEXUS ACCESS — Build and Test Status

Date: 2026-12-05 (updated 2026-12-06 for the combined build)
Increment: adaptive capability/profile foundation and UI panel

## Package

Windows source package with installer and launcher scripts. It is not a signed installer or prebuilt `.exe`.

## Supported target policy

- Windows 10 / Windows 11 x64 is the current installation/validation target.
- Python 3.10-3.14 64-bit is supported. Python 3.13.14 is the current test environment; the project metadata declares `requires-python = ">=3.10"`.
- macOS and Linux code paths exist, but this package has not been validated on those systems.
- First install requires internet access to install Python dependencies; offline runtime is supported only when all required local engines/models are installed.

## Changes in this increment

- Added `core.adaptive.CapabilityRegistry` with explicit capability and permission states.
- Added versioned profile validation, including rejection of secrets and module `enabled` flags.
- Added deterministic manual/guided/context proposal evaluation, manual override precedence, capability blocking, approval gates and rollback snapshots.
- Added the Adaptive profiles UI panel with capability table, preview, explicit apply confirmation and rollback.
- Connected privacy sensor indicators and a non-invasive native accessibility backend probe to capability status.
- Preserved the no-auto-start invariant: profiles do not activate camera, microphone or any other module.
- Copied the user's v1.0 specification into `docs/specification/` and added the prototype/research integration map.

## Checks run in this packaging environment

- `python -m compileall -q core modules ui main.py tests tools`: passed.
- New adaptive engine tests: **13 passed**.
- Non-Qt test selection: **149 passed, 4 skipped, 8 deselected**.
- Broader selected suite before excluding Qt-dependent cases: **151 passed, 6 failed due to missing PyQt6, 4 skipped**.
- Full `pytest -q`: collection blocked by missing `PyQt6` in five Qt-dependent test modules.
- Environment: Linux sandbox for the 2026-12-05 increment; the combined 2026-12-06 build was retested on Windows with Python 3.13.14 and PyQt6 (**224 passed**).

The 8 deselected tests are Qt-dependent test cases within mixed test modules; the 5 fully Qt-dependent modules were excluded from the non-Qt run. These results do not certify the GUI.

## Not verified

- Qt GUI launch and adaptive panel interaction.
- Windows 10/11 installation, UI Automation, focus switching or input injection.
- macOS AX/TCC and Linux AT-SPI/X11/Wayland runtime.
- Webcam, microphone, speech, OCR language data or physical hardware.
- Browser extension and web page DOM integration.
- Android Gradle build/device test or iOS Xcode/device test.
- Signed installer or standalone executable.
- Human usability evaluation with disabled users.

## Install

1. Extract to a user-writable folder, e.g. `%USERPROFILE%\Apps\NEXUS_ACCESS`.
2. Install Python 3.13 64-bit (Python 3.10-3.14 supported).
3. Run `INSTALL_NEXUS_ACCESS_WINDOWS.bat`.
4. Run `RUN_NEXUS_ACCESS_WINDOWS.bat`.
5. Open **Adaptive profiles** to inspect capability states and preview profile settings. Open **Privacy & consent** before enabling voice or gaze.

Do not disable Windows security controls or install kernel/virtual-device drivers to make optional integrations work.
