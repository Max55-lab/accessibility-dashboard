"""EyeTracker adapter package.

Reference implementations this design adapts from:

* ``IkmalAzis/ai-eye-control`` -- iris landmark ratios, gaze-direction classes
  (left/right/up/down), double-blink gesture and action cooldown.
* ``OjasMore25/eye-tracker-mouse`` -- eyelid aperture blink detection and
  landmark-to-cursor mapping via PyAutoGUI.
* ``Dont-Copy-That-Floppy/Eye-Tracking-Cursor`` -- multi-point calibration,
  single/double/long blink semantics and smoothing requirements.
* ``Tahsan-Habib/eye-controlled-mouse`` -- MediaPipe Face Landmarker/One Euro
  filter approach and model lifecycle.

Unlike those prototypes, this adapter is hardware-agnostic, calibration-based,
cross-platform and exposes a plugin API instead of hard-coded actions.
"""
