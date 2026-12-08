from __future__ import annotations

from sidro.core.bcs import (
    BCS_LABEL,
    LANGUAGE_CHOICES,
    bcs_phrases,
    is_bcs,
    language_code,
    menu_label,
    sidebar_text,
)
from sidro.core.phrases import DEFAULT_PHRASES, phrase_labels, phrase_text


def test_bcs_is_recognised_from_the_label_or_a_language_code():
    assert is_bcs(BCS_LABEL)
    assert is_bcs("bs")
    assert is_bcs("hr")
    assert not is_bcs("English")
    assert not is_bcs("")


def test_language_choices_are_english_and_bcs():
    assert LANGUAGE_CHOICES == ("English", BCS_LABEL)


def test_phrase_board_switches_with_the_language():
    custom = {"Trebam vodu": "Molim vas donesite mi vodu"}
    english = phrase_labels(custom)
    bcs = phrase_labels(custom, BCS_LABEL)
    assert "Yes" in english
    assert "Da" in bcs and "Yes" not in bcs
    assert bcs[-1] == "Trebam vodu"
    assert phrase_text("Da", custom, BCS_LABEL) == "Da"
    assert phrase_text("Nema", custom, BCS_LABEL) == "Nema"
    assert bcs_phrases("English") == ()
    assert DEFAULT_PHRASES[0] == "Yes"


def test_menu_labels_and_sidebar_follow_the_interface_switch():
    assert menu_label("Start here", False) == "Start here"
    assert menu_label("Start here", True) == "Početak"
    assert menu_label("Unknown page", True) == "Unknown page"
    assert sidebar_text(False)[0] == "HELPERS"
    assert sidebar_text(True)[0] == "POMOĆNICI"


def test_speech_language_code_for_bcs_and_english():
    assert language_code(BCS_LABEL) == "bs"
    assert language_code("English") == "en"
