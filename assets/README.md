# Assets

Runtime assets are intentionally optional. The dashboard embeds its stylesheet
(`ui/theme.py`) and MediaPipe downloads/uses its own FaceMesh model at runtime.

Place optional files here:

- `icons/` — SVG/PNG icons for custom module plugins.
- `models/` — Vosk speech models (`vosk-model-small-sr-rs-0.15`, etc.) and any
  custom torch gaze-estimation weights. Set their paths in the Configuration UI
  or `config.json`; no path is hard-coded. `face_landmarker.task` is placed here
  automatically by the eye tracker on first use with MediaPipe >= 1.0.
- `sounds/` — short WAV/MP3 feedback cues for switch selection.
