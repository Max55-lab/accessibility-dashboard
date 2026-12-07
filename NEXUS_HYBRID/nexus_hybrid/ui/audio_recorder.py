"""Microphone recording for voice commands using QtMultimedia.

Recording only starts when the user presses the button; audio stays in a
temporary WAV file on this computer until it is transcribed or deleted.
"""

from __future__ import annotations

import tempfile
import wave
from typing import Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

try:  # QtMultimedia is part of PyQt6 but audio plugins can be absent.
    from PyQt6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices  # type: ignore
except Exception:  # pragma: no cover - import guard
    QAudioFormat = QAudioSource = QMediaDevices = None  # type: ignore


class AudioRecorder(QObject):
    finished = pyqtSignal(str)  # wav path
    failed = pyqtSignal(str)
    level = pyqtSignal(int)

    def __init__(self, seconds: int = 5, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.seconds = max(1, int(seconds))
        self._source = None
        self._device_io = None
        self._buffer = bytearray()
        self._format = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.stop)

    @property
    def recording(self) -> bool:
        return self._source is not None

    @property
    def available(self) -> bool:
        if QAudioSource is None or QMediaDevices is None:
            return False
        try:
            return not QMediaDevices.defaultAudioInput().isNull()
        except Exception:
            return False

    def start(self) -> tuple[bool, str]:
        if self.recording:
            return False, "Already recording."
        if not self.available:
            return False, (
                "No microphone was found, or the Qt multimedia audio plugin is missing. "
                "Voice commands need a working default microphone."
            )
        try:
            fmt = QAudioFormat()
            fmt.setSampleRate(16000)
            fmt.setChannelCount(1)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            device = QMediaDevices.defaultAudioInput()
            source = QAudioSource(device, fmt)
            device_io = source.start()
            if device_io is None:
                return False, "The microphone could not be opened."
        except Exception as exc:
            return False, f"Could not start recording: {exc}"
        self._source = source
        self._device_io = device_io
        self._buffer = bytearray()
        self._format = fmt
        device_io.readyRead.connect(self._drain)
        self._timer.start(self.seconds * 1000)
        return True, f"Recording for {self.seconds} seconds..."

    def _drain(self) -> None:
        if self._device_io is None:
            return
        try:
            data = self._device_io.readAll()
            raw = bytes(data)
        except Exception:
            return
        if raw:
            self._buffer.extend(raw)
            peak = max((abs(int.from_bytes(raw[i : i + 2], "little", signed=True)) for i in range(0, min(len(raw), 400) - 1, 2)), default=0)
            self.level.emit(min(100, int(peak / 327)))

    def stop(self) -> None:
        self._timer.stop()
        source, self._source = self._source, None
        buffer = bytes(self._buffer)
        self._buffer = bytearray()
        if source is not None:
            try:
                source.stop()
            except Exception:
                pass
        if not buffer:
            self.failed.emit("Nothing was recorded. Check the microphone and try again.")
            return
        try:
            handle, path = tempfile.mkstemp(prefix="nexus_voice_", suffix=".wav")
            import os

            os.close(handle)
            with wave.open(path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(buffer)
        except Exception as exc:
            self.failed.emit(f"Could not save the recording: {exc}")
            return
        self.finished.emit(path)
