"""Steerable read-aloud: split text into sentences the reader can step through."""

from __future__ import annotations

import re
from typing import List

_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n{2,}")

DEFAULT_CHUNK = 220


def _pieces(sentence: str, max_chars: int) -> List[str]:
    """Cut one over-long sentence at spaces so no spoken chunk runs on."""
    pieces: List[str] = []
    rest = sentence
    while len(rest) > max_chars:
        cut = rest.rfind(" ", 0, max_chars)
        cut = cut if cut > 0 else max_chars
        pieces.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return [piece for piece in pieces if piece]


def split_sentences(text: str, max_chars: int = DEFAULT_CHUNK) -> List[str]:
    """Sentences in reading order, with very long ones cut into speakable pieces."""
    if not (text or "").strip():
        return []
    chunks: List[str] = []
    for raw in _SENTENCE_BREAK.split(text.strip()):
        sentence = " ".join(raw.split())
        if sentence:
            chunks.extend(_pieces(sentence, max(40, int(max_chars))))
    return chunks


class Reader:
    """Holds a text and the sentence the user is on."""

    def __init__(self, text: str = "") -> None:
        self.sentences: List[str] = []
        self.index = 0
        self.load(text)

    def load(self, text: str) -> None:
        self.sentences = split_sentences(text)
        self.index = 0

    @property
    def total(self) -> int:
        return len(self.sentences)

    def current_sentence(self) -> str:
        if not self.sentences:
            return ""
        return self.sentences[min(self.index, self.total - 1)]

    def next_sentence(self) -> str:
        if self.index < self.total - 1:
            self.index += 1
        return self.current_sentence()

    def previous_sentence(self) -> str:
        if self.index > 0:
            self.index -= 1
        return self.current_sentence()

    def position(self) -> str:
        if not self.sentences:
            return "Nothing loaded yet."
        return f"Sentence {self.index + 1} of {self.total}"
