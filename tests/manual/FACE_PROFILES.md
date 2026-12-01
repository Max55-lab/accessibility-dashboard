# Face profiles — manual checks

Offline tests cover signatures, gating and bus events with fake cameras. They do
not cover real devices, OS permissions or screen readers. Run this checklist on
the target machine before calling the feature ready.

## Before you start

- [ ] This is a shared computer and face selection is only a convenience, not
      authentication.
- [ ] No model is downloaded. `GazeProcessor` is constructed with
      `allow_download=False`; if the MediaPipe `.task` file is missing, the
      status must say so and no image may be stored.
- [ ] Save two real person profiles on **Privacy & consent** first.

## Consent and privacy

- [ ] With `Use the camera to recognise me` off, *Enrol face* and *Recognise now*
      do not open the camera; the status explains the missing opt-in.
- [ ] With camera consent off on the same page, neither button opens the camera.
- [ ] While capture runs, the camera indicator is visible; when it ends or
      fails, the indicator turns off and the camera LED goes out.
- [ ] `assets/face_profiles.json` contains only numbers and names — no photo,
      no path, no network traffic (verify with an offline firewall profile).
- [ ] `Delete person`, *Forget face*, and **Delete all local data** remove the
      right signatures; the last action deletes the whole file.

## Capture quality

- [ ] Good light: *Enrol face for selected person* reports `Snimanje lica: 2/5…`
      and finishes with a saved signature.
- [ ] Poor light / person turned away: the status says the face was not
      detected, the buttons become enabled again, and no profile is changed.
- [ ] Start the eye tracker, then try face capture on the same camera index:
      the status says Eye Tracking is using the camera. Stop the eye tracker and
      capture works.
- [ ] Set eye tracker to a different camera index (when the machine has two
      cameras): face capture is allowed while both run.

## Profile switching and accessibility

- [ ] Manual *Recognise now* switches only the selected person's settings; no
      module starts automatically.
- [ ] With `face_recognize_on_start` on and `face_confirm_on_start` on, a startup
      match shows a **Switch profile** dialog. **No** keeps the old profile;
      **Yes** switches it. Manual *Recognise now* does not ask again.
- [ ] A wrong guess can be corrected immediately with the person combo box.
- [ ] With NVDA/Orca/JAWS/VoiceOver running: progress, the confirmation prompt,
      success and failure are announced once, without duplicating the external
      screen reader's voice.
- [ ] All face controls are reachable by Tab and have readable names; the
      dialog returns focus to the button/page that opened it.
- [ ] Nothing in this flow asks for a password, PIN or cloud account.
