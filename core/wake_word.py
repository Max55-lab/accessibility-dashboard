"""Offline wake-word gate for the voice adapter.

A wake word is deliberately kept separate from speech recognition: Vosk already
transcribes audio, this class only decides *which* transcript is allowed to
become a command.  That means no second microphone stream, no second model and
no cloud service.  openWakeWord has better acoustic models, but ships only
English ones; a Vosk grammar with ``hey dashboard`` works with the same model
the user already downloaded for commands (including non-English setups).

The gate is a pure function of text + time, so it can be tested without a
microphone, Vosk or sounddevice.
"""

from __future__ import annotations

import re
import time
from typing import Any, Iterable, List, Optional

_TOKEN = re.compile(r"\w+", re.UNICODE)


def tokens(text: Any) -> List[str]:
    """Lower-case word tokens; punctuation is ignored so "hey, dashboard" works."""

    return [match.group(0).casefold() for match in _TOKEN.finditer(str(text or ""))]


class WakeWordGate:
    """Arms on a wake phrase, then passes command text until the timeout.

    ``feed`` returns the text that should reach the command registry.  An empty
    return means either "not armed yet" (the wake word was absent) or "wake word
    heard, nothing else spoken in this utterance".  ``status`` is used by the
    GUI and by the ``koji glas``-style announcements.
    """

    DEFAULT_PHRASES: tuple[str, ...] = ("hey dashboard", "hello dashboard")

    def __init__(
        self,
        phrases: Optional[Iterable[str]] = None,
        timeout_s: float = 6.0,
    ) -> None:
        values = list(phrases) if phrases is not None else list(self.DEFAULT_PHRASES)
        self.phrases: List[List[str]] = [tokens(value) for value in values]
        self.phrases = [phrase for phrase in self.phrases if phrase]
        self.timeout_s = max(0.5, float(timeout_s))
        self._armed_until = 0.0
        self.last_wake = ""

    def configure(self, phrases: Optional[Iterable[str]] = None, timeout_s: Optional[float] = None) -> None:
        if phrases is not None:
            rebuilt = [tokens(value) for value in phrases]
            self.phrases = [phrase for phrase in rebuilt if phrase]
        if timeout_s is not None:
            self.timeout_s = max(0.5, float(timeout_s))

    def is_armed(self, now: Optional[float] = None) -> bool:
        return (now if now is not None else time.monotonic()) < self._armed_until

    def disarm(self) -> None:
        self._armed_until = 0.0

    def arm(self, now: Optional[float] = None) -> None:
        """Arm from the dedicated wake recogniser (no phrase in this text)."""

        self._armed_until = (now if now is not None else time.monotonic()) + self.timeout_s

    def strip(self, text: Any) -> str:
        """Remove a leading wake phrase, preserving the case of named targets.

        Profile names and dictated text are case-sensitive for the user ("Ana"
        is not "ana"), so this works on the original transcript rather than on
        the lower-cased tokens used for phrase detection.
        """

        original = str(text or "").strip()
        for phrase in self.phrases:
            separator = r"[\s,.;:!?-]+"
            pattern = r"\b" + separator.join(re.escape(word) for word in phrase) + r"\b"
            match = re.search(pattern, original, re.IGNORECASE)
            if match:
                self.last_wake = original[match.start() : match.end()]
                return original[match.end() :].strip(" ,.;:!?-")
        return original

    def _wake_end(self, words: List[str]) -> int:
        """Return the index just after the first wake phrase, or -1."""

        for phrase in self.phrases:
            width = len(phrase)
            for start in range(len(words) - width + 1):
                if words[start : start + width] == phrase:
                    return start + width
        return -1

    def feed(self, text: Any, now: Optional[float] = None) -> str:
        moment = now if now is not None else time.monotonic()
        words = tokens(text)
        if not words:
            return ""
        end = self._wake_end(words)
        if end >= 0:
            self._armed_until = moment + self.timeout_s
            self.last_wake = " ".join(words[:end])
            return " ".join(words[end:])
        if not self.is_armed(moment):
            return ""
        return " ".join(words)

    def status(self, now: Optional[float] = None) -> str:
        return "armed" if self.is_armed(now) else "waiting"
