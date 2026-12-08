"""Recording, local transcription and turning words into actions."""

from __future__ import annotations

import threading
import time

from PyQt6.QtWidgets import QMessageBox

from sidro.core.apps import find_app, launch_app
from sidro.core.voice import (
    VOICE_KEYPAD,
    available_backends,
    needs_confirmation,
    parse_command,
    recognize_file,
    supported_commands_text,
)
from sidro.ui.audio_recorder import AudioRecorder
from sidro.ui.scan_overlay import ScanAction, ScanOverlay


class VoiceMixin:
    """Recording, local transcription and turning words into actions."""
    def start_voice(self) -> None:
        if self.guard.locked:
            self._notify("Panic lock", "The panic lock is on. Turn it off in Tutorial & help first.", warning=True)
            return
        # F10 is both a global key and a local shortcut; and the key repeats
        # while it is held. Debounce so one press is one action.
        now = time.monotonic()
        if now - self._voice_toggle_at < 0.35:
            return
        self._voice_toggle_at = now
        # A second press stops listening and transcribes. This is the part that
        # used to work backwards: pressing F10 again complained "already
        # recording" instead of ending the command.
        if self.recorder is not None and self.recorder.recording:
            self.stop_voice()
            return
        if not available_backends():
            self.open_voice_keypad()
            return
        if self.recorder is None:
            self.recorder = AudioRecorder(seconds=self.voice_len_slider.value(), parent=self)
            self.recorder.finished.connect(self._on_voice_clip)
            self.recorder.failed.connect(self._on_voice_failed)
            self.recorder.level.connect(self.voice_progress.setValue)
        self.recorder.seconds = self.voice_len_slider.value()
        self.recorder.auto_stop = bool(self.store.data.get("voice_auto_stop", True))
        ok, msg = self.recorder.start()
        if not ok:
            self.voice_status.setText(msg)
            self._notify("Voice input", msg, warning=True)
            return
        self._set_voice_recording(True)
        self.voice_status.setText(msg + " Speak now; press F10 again or Stop listening when done.")
        self.voice_progress.setValue(0)
        self._cue("on")
        self._update_banner()

    def stop_voice(self) -> None:
        if self.recorder is not None and self.recorder.recording:
            self.voice_status.setText("Transcribing on this computer...")
            self.recorder.stop()
            self._set_voice_recording(False)
            self._cue("off")

    def _set_voice_recording(self, recording: bool) -> None:
        button = getattr(self, "voice_btn", None)
        if button is not None:
            button.setText("Stop listening (F10)" if recording else "Press and speak (F10)")
            button.setObjectName("Primary" if recording else "")
            from sidro.ui.widgets import restyle

            restyle(button)
        stop = getattr(self, "voice_stop_btn", None)
        if stop is not None:
            stop.setEnabled(bool(recording))

    # ---------- the fallback that needs no microphone or engine ----------
    def open_voice_keypad(self) -> None:
        """One-switch command grid, scanned with the same Space/arrow keys as scanning."""
        # F10 arrives twice when the local shortcut and the global key are both
        # on; a second full-screen grid would be impossible to close again.
        if self.command_scan is not None:
            if self.command_scan.isVisible():
                self.command_scan.raise_()
                return
            self.command_scan.stop()
            self.command_scan = None
        if self.scan is not None:
            self.scan.stop()
            self.scan = None
        self._goto("input", announce=False)
        self._announce(
            "No speech engine is installed, so here are the commands as buttons. "
            "Space chooses the highlighted one; Escape cancels.",
            cue="done",
        )
        self.voice_status.setText(
            "No speech engine found - use the command buttons, or install one from External tools."
        )
        # A visible Cancel tile matters for switch users who cannot reach Escape.
        actions = [ScanAction(phrase, label) for label, phrase in VOICE_KEYPAD]
        actions.append(ScanAction("__cancel__", "Cancel", "Close this grid"))
        overlay = ScanOverlay(
            actions,
            self,
            title="Voice commands",
        )
        overlay.chosen.connect(self.run_voice_phrase)
        overlay.cancelled.connect(self._on_command_scan_closed)
        self.command_scan = overlay
        overlay.start(interval_ms=self.scan_slider.value(), columns=int(self.scan_columns.currentText()))
        self.bus.publish("voice.keypad", {"commands": len(VOICE_KEYPAD)})

    def _on_command_scan_closed(self) -> None:
        self.command_scan = None
        self._update_banner()

    def run_voice_phrase(self, phrase: str) -> None:
        """Run a keypad command through exactly the same path as spoken words."""
        self.command_scan = None
        if phrase == "__cancel__":
            self.voice_status.setText("Cancelled.")
            self._update_banner()
            self._announce("Cancelled.", cue="off")
            return
        self.voice_status.setText(f"Command: {phrase}")
        self.bus.publish("voice.command", {"phrase": phrase})
        self._run_intent(parse_command(phrase, self.store.data.get("custom_phrases")), phrase)

    def _on_voice_failed(self, message: str) -> None:
        self._set_voice_recording(False)
        self.voice_status.setText(message)
        self.bus.publish("voice.failed", {"error": message})
        self._announce(message)
        self._update_banner()

    def _on_voice_clip(self, path: str) -> None:
        self._set_voice_recording(False)
        self.voice_status.setText("Transcribing on this computer...")
        self.bus.publish("voice.recorded", {"path": path})

        language = str(self.store.data.get("voice_language", "auto") or "auto")

        def work() -> None:
            text, err = recognize_file(path, language=language)
            self.voice_done.emit(text, err)

        threading.Thread(target=work, daemon=True).start()

    def _on_voice_done(self, text: str, error: str) -> None:
        self._update_banner()
        if error:
            self.voice_status.setText(error)
            self._announce(error)
            return
        self.voice_status.setText(f"Heard: {text}")
        self.bus.publish("voice.transcript", {"text": text})
        # Say what was heard before acting: a blind user needs the correction
        # path as much as the command itself.
        self._announce(f"Heard: {text}")
        self._run_intent(parse_command(text, self.store.data.get("custom_phrases")), text)

    def _run_intent(self, intent, spoken: str = "") -> None:
        action, argument = intent.action, intent.argument
        if needs_confirmation(intent):
            pending = self._pending_voice.get("action")
            fresh = time.monotonic() - float(self._pending_voice.get("at", 0.0)) <= 12.0
            if pending != action or not fresh:
                self._pending_voice = {"action": action, "at": time.monotonic()}
                hint = f"Say or press '{spoken.strip() or action}' again within 12 seconds to confirm."
                self.voice_status.setText(hint)
                self.bus.publish("voice.confirm", {"action": action})
                self._speak("Please say or press it again to confirm.")
                return
            self._pending_voice = {}
        self.bus.publish("voice.intent", {"action": action, "argument": argument})
        if action == "open_app":
            app = find_app(self.apps, argument)
            if app is None:
                self._speak(f"I could not find an app called {argument}.")
                self.voice_status.setText(f"No installed app matched '{argument}'. Rescan on Apps & windows.")
                return
            ok, msg = launch_app(app)
            self.voice_status.setText(msg)
            if not ok:
                self._speak(msg)
            return
        if action == "read_clipboard":
            self.read_clipboard()
        elif action == "click":
            ok, msg = self.pointer.click()
            self.voice_status.setText("Clicked." if ok else msg)
        elif action == "key":
            self.pointer.send_key(argument)
        elif action == "type":
            self.pointer.type_text(argument)
        elif action == "scroll":
            self.pointer.scroll(argument)
        elif action == "keyboard":
            self.open_keyboard()
        elif action == "scan":
            self.start_scanning()
        elif action == "help":
            self._goto("help")
        elif action == "lock":
            self.toggle_lock()
        elif action == "stop_all":
            self.stop_everything()
        else:
            self._speak("I did not understand that. " + supported_commands_text())
