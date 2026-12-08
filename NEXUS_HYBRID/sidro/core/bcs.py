"""Bosnian / Croatian / Serbian (BCS) support.

The app speaks English by default. This module adds a focused BCS mode for the
parts that matter most to a person using it: the phrase board, the spoken
voice and OCR. Voice commands in both languages already live in
``core/voice.py``; this module supplies the wording everything else uses.

The three languages share most of their vocabulary. Latin script is used
throughout, so text is readable on every platform and in every font.
"""

from __future__ import annotations

from typing import Tuple

BCS_LABEL = "Bosnian / Croatian / Serbian (BCS)"
LANGUAGE_CHOICES: Tuple[str, ...] = ("English", BCS_LABEL)

# BCS phrase board. Short enough to stay readable as large buttons.
BCS_PHRASES: Tuple[str, ...] = (
    "Da",
    "Ne",
    "Hvala",
    "Molim vas pomozite mi",
    "Trebam pauzu",
    "Sačekajte molim vas",
    "Zdravo",
    "Doviđenja",
    "Više",
    "Stani",
)

# Tesseract language data, most specific first.
BCS_TESSERACT_LANGUAGES: Tuple[str, ...] = ("bos", "hrv", "srp_latn", "eng")

# Tags found in voices and speech engines. Includes both BCS and English names
# because pyttsx3 reports different values per platform.
BCS_SPEECH_TAGS: Tuple[str, ...] = (
    "bs",
    "hr",
    "sr",
    "bos",
    "hrv",
    "srp",
    "bosnian",
    "croatian",
    "serbian",
)

BCS_WHISPER_CODE = "bs"

# Sidebar text for each language: (section heading, brand subtitle).
SIDEBAR_TEXT = {
    "English": ("HELPERS", "ONE APP FOR EASIER COMPUTING"),
    BCS_LABEL: ("POMOĆNICI", "LAKŠE KORIŠTENJE RAČUNARA"),
}

# Sidebar menu and page headings. Keys are the English labels used in
# PAGE_BUILDERS, so the two stay in step.
MENU_LABELS = {
    "Start here": "Početak",
    "Hands-free input": "Rad bez ruku",
    "Apps & windows": "Programi i prozori",
    "Web": "Web",
    "Read aloud": "Čitanje naglas",
    "Display & comfort": "Prikaz i udobnost",
    "External tools": "Vanjski alati",
    "Cognitive support": "Kognitivna podrška",
    "Tutorial & help": "Uputstvo i pomoć",
}

PAGE_SUBTITLES = {
    "Pick one helper. Everything works on a normal laptop - no extra hardware needed.":
        "Odaberite jednu pomoć. Sve radi na običnom laptopu - dodatna oprema nije potrebna.",
    "Built for tremors, limited reach, one hand, or no hand movement at all.":
        "Napravljeno za tremor, ograničen doseg, jednu ruku ili potpuno bez pokreta ruku.",
    "Programs on this computer, windows already open, and your browser - in big lists you can hear.":
        "Programi na ovom računaru, već otvoreni prozori i vaš preglednik - u velikim listama koje možete čuti.",
    "Spoken by a voice on this computer. Nothing is uploaded anywhere.":
        "Čita glas na ovom računaru. Ništa se ne šalje nigdje.",
    "Large targets, calm colours, one consistent layout. Settings stay on this computer.":
        "Velike mete, mirne boje i jedan dosljedan raspored. Postavke ostaju na ovom računaru.",
    "Optional programs this app can use - OCR, offline speech, screen readers, keyboard remapping. "
    "Nothing is installed or started without you.":
        "Opcionalni programi koje ova aplikacija može koristiti - OCR, govor bez interneta, "
        "čitači ekrana i premapiranje tastature. Ništa se ne instalira ni pokreće bez vas.",
    "Tools for focus, memory and calm computing. ADHD, autism, dyslexia and "
    "other cognitive differences are supported here. Everything is optional.":
        "Alati za fokus, pamćenje i mirno računarstvo. ADHD, autizam, disleksija i "
        "druge kognitivne razlike su podržane ovdje. Sve je opcionalno.",
    "A short walkthrough, honest limits, and the open-source work behind this app.":
        "Kratko uputstvo, iskrena ograničenja i rad otvorenog koda na kojem se zasniva ova aplikacija.",
}


def menu_label(english: str, bcs: bool) -> str:
    """The sidebar/heading label for the chosen language."""
    return MENU_LABELS.get(english, english) if bcs else english


def page_subtitle(english: str, bcs: bool) -> str:
    """The page subtitle for the chosen language."""
    return PAGE_SUBTITLES.get(english, english) if bcs else english


def sidebar_text(bcs: bool) -> Tuple[str, str]:
    """(section heading, brand subtitle) for the sidebar."""
    return SIDEBAR_TEXT[BCS_LABEL if bcs else "English"]


def is_bcs(language: str) -> bool:
    """True for the BCS choice (or a plain BCS language code)."""

    value = str(language or "").strip().lower()
    return value.startswith(("bosnian", "croatian", "serbian", "bcs", "bs", "hr", "sr"))


def language_code(language: str) -> str:
    """Whisper / speech language code for a stored language choice."""

    return BCS_WHISPER_CODE if is_bcs(language) else "en"


def bcs_phrases(language: str) -> Tuple[str, ...]:
    return BCS_PHRASES if is_bcs(language) else ()
