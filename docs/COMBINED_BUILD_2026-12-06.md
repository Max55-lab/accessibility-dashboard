# NEXUS ACCESS — Combined build, 2026-12-06

## What was combined

- Base desktop application: `My_Program_2026-12-05` (PyQt6 modular dashboard).
- Windows hardening: `NEXUS_ACCESS_Windows_Program_v2_2026-12-05.zip`
  (installer, doctor, PDF OCR, OpenDyslexic selector, launch hardening).
- Adaptive/profile increment and browser companion:
  `NEXUS_ACCESS_v4_Browser_Companion_2026-12-05.zip`
  (`core/adaptive/`, Adaptive profiles page, capability registry,
  `integrations/browser_companion/`, specification and research docs).
- Historical Tkinter starters, mobile scaffolding and kernel/hardware-only
  prototypes were intentionally not merged. They would create competing entry
  points rather than add usable desktop behaviour.

## Integration fixes made after copying v4

- `pyproject.toml` now declares `requires-python = ">=3.10"` instead of the
  v2/v4 `>=3.11,<3.13` gate. The application and tests run on Python 3.13.14.
- `tools/doctor.py` accepts Python 3.10-3.14 and reports the tested version,
  instead of failing on 3.13.
- `INSTALL_NEXUS_ACCESS_WINDOWS.bat` and `RUN_NEXUS_ACCESS_WINDOWS.bat` find a
  supported 64-bit interpreter automatically (3.14, 3.13, 3.12, 3.11, 3.10 or
  `python` on PATH) and only reject 32-bit or older runtimes.
- Fixed the v2/v4 launch fallback in `modules/app_bridge/discovery.py`: the
  availability helper returns a boolean, so launching now resolves a real path
  with `shutil.which()` and never passes `True` to `subprocess.Popen`.
- Adaptive profiles now actually apply their bounded display preferences
  (`ui_scale_percent`, `font_family`, `high_contrast`, `reduced_motion`), not
  only module settings. `MainWindow` listens for `ui.preferences` and
  `ui.preferences.rollback`, applies them live, saves immediately and restores
  the previous values on rollback.
- Added a `reduced_motion` setting (Settings page + config default + validation)
  that disables Qt menu/combo/tooltip animations.
- Fixed sensor capability state after a camera/microphone stops: it returns to
  `not_tested` (when consented) or `permission_required`, not a stale
  `available` state.
- Adaptive panel enables **Apply** when a profile contains only display
  preferences and reports how many preferences will be applied.
- Updated Windows quick-start, README, installer and status docs to the
  supported Python range.

## Verification

- `python -m pytest -q` - **224 passed** (Windows, Python 3.13.14, PyQt6).
  The two OCR integration tests skip automatically when Tesseract or OCRmyPDF
  is not installed.
- `python tools/doctor.py` — exits successfully; `Supported Python: YES`.
- `python -m compileall -q core modules ui tests tools main.py` — passes.
- ZIP verification: the final `My_Program_2026-12-06_v5_combined.zip` was
  extracted to a clean folder and the full suite passed there (**224 passed**),
  and `tools/doctor.py` exited 0 with `Supported Python: YES`.

## Known gaps / next work

1. Physical Windows validation of UI Automation, focus switching and input
   injection on real target applications.
2. macOS AX/TCC and Linux AT-SPI/X11/Wayland runtime validation.
3. Manual GUI review of the Adaptive profiles and browser companion flows on a
   physical desktop; automated tests cover the logic, not visual usability.
4. Optional local tools were installed on the build machine after the first
   verification: Tesseract 5.4 with `eng`, `bos`, `hrv` and `srp_latn` data,
   `pytesseract`, OCRmyPDF 17.15, QPDF 12.4 and FFmpeg 9.1. A local OCR test
   and a searchable-PDF test both passed. Ghostscript is not installed;
   OCRmyPDF succeeded through speculative PDF/A conversion, but some
   PDF/A or rasterization edge cases may still require it. `whisper-cli`
   remains absent.
5. Browser extension must be loaded unpacked and tested against real pages.
6. Hardware-dependent features (camera calibration quality, microphone,
   eye tracking accuracy) need a human usability session.
7. The repository layout was restored at the git root after packaging. The
   combined code is committed on `main` and pushed to the public
   `Max55-lab/modular-accessibility-dashboard` repository. `Hackaton/`
   (ZIP deliverables) and `Profesor/` are intentionally gitignored and stay
   local. The private `accessibility-dashboard` repository was not touched.
