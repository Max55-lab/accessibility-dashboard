"""Phrase board text and custom voice phrases.

A phrase board lets someone say a whole sentence with one press. The same
phrases can also be spoken: the wording in the board is matched by the voice
command parser, so the two features share one list.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

DEFAULT_PHRASES = (
    "Yes",
    "No",
    "Thank you",
    "Please help me",
    "I need a break",
    "Wait please",
    "Hello",
    "Goodbye",
    "More",
    "Stop",
)

MAX_PHRASE_CHARS = 80


def clean_phrase(text: str) -> str:
    """One line, no stray spaces, capped so a button stays readable."""
    return " ".join(str(text or "").split())[:MAX_PHRASE_CHARS]


def phrase_entries(custom: Dict[str, str] | None) -> List[Tuple[str, str]]:
    """(label, text to type) for every button: built-ins first, then the user's."""
    entries = [(label, label) for label in DEFAULT_PHRASES]
    seen = {label.lower() for label in DEFAULT_PHRASES}
    for raw_label, raw_text in (custom or {}).items():
        label = clean_phrase(raw_label)
        if label and label.lower() not in seen:
            seen.add(label.lower())
            entries.append((label, clean_phrase(raw_text) or label))
    return entries


def phrase_labels(custom: Dict[str, str] | None) -> List[str]:
    return [label for label, _text in phrase_entries(custom)]


def phrase_text(label: str, custom: Dict[str, str] | None) -> str:
    return dict(phrase_entries(custom)).get(clean_phrase(label), clean_phrase(label))
