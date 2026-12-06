"""Open the operating system's native accessibility settings.

Ported as a small, safe addition (prototype review): a discoverable path for
the user to grant permissions, enable a native screen reader, magnifier,
captions, eye control or speech.  This opens a *settings page*; it injects no
input and needs no safety confirmation, but it never raises -- callers get
``(ok, message)`` and should surface the message when ``ok`` is false.

Cross-platform and best-effort.  Exact destinations depend on the OS / desktop
environment, so unknown keys fall back to the general accessibility page and
Linux tries several known control-centre commands.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from typing import Optional, Tuple

# Windows ``ms-settings:`` destinations.
_WINDOWS_URIS = {
    # Microsoft documents these Ease of Access URIs for Windows Settings.
    # They remain the supported URI names on current Windows 11 builds.
    "general": ("ms-settings:easeofaccess",),
    "narrator": ("ms-settings:easeofaccess-narrator",),
    "screen_reader": ("ms-settings:easeofaccess-narrator",),
    "magnifier": ("ms-settings:easeofaccess-magnifier",),
    "captions": ("ms-settings:easeofaccess-closedcaptioning",),
    "eye_control": ("ms-settings:easeofaccess-eyecontrol",),
    "speech": ("ms-settings:speech", "ms-settings:easeofaccess-speechrecognition"),
    "keyboard": ("ms-settings:easeofaccess-keyboard",),
    "mouse": ("ms-settings:easeofaccess-mouse",),
    "display": ("ms-settings:easeofaccess-display",),
    "audio": ("ms-settings:easeofaccess-audio",),
    "screenreader": ("ms-settings:easeofaccess-narrator",),
}

# Linux desktop-environment commands, tried in order (first that exists wins).
_LINUX_COMMANDS = {
    "general": (
        ("gnome-control-center", "universal-access"),
        ("gnome-control-center",),
        ("systemsettings", "kcm_access"),
        ("xfce4-accessibility-settings",),
        ("cinnamon-settings", "accessibility"),
        ("mate-control-center",),
    ),
    "speech": (
        ("gnome-control-center", "sound"),
        ("gnome-control-center",),
    ),
    "keyboard": (
        ("gnome-control-center", "keyboard"),
        ("gnome-control-center", "universal-access"),
        ("gnome-control-center",),
    ),
    "mouse": (
        ("gnome-control-center", "mouse"),
        ("gnome-control-center", "universal-access"),
        ("gnome-control-center",),
    ),
}

_MACOS_PREF_URI = (
    "x-apple.systempreferences:com.apple.preference.universalaccess"
)


def open_accessibility_settings(what: str = "general") -> Tuple[bool, str]:
    """Open OS accessibility settings for ``what``; never raises.

    ``what`` is a stable key; unknown values fall back to the general
    accessibility page.  Returns ``(ok, human_message)``.
    """

    key = (what or "general").strip().lower() or "general"
    system = platform.system()
    try:
        if system == "Windows":
            uri = _WINDOWS_URIS.get(key, _WINDOWS_URIS["general"])
            os.startfile(uri)  # type: ignore[attr-defined]  # noqa: S606
            return True, f"Opened Windows accessibility settings: {uri}"
        if system == "Darwin":
            subprocess.Popen(  # noqa: S603
                ["open", _MACOS_PREF_URI],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, "Opened macOS Accessibility settings."
        # Linux / other: best-effort; many desktops differ, no guarantee.
        commands = _LINUX_COMMANDS.get(key, _LINUX_COMMANDS["general"])
        for command in commands:
            if shutil.which(command[0]):
                subprocess.Popen(  # noqa: S603
                    list(command),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True, f"Opened accessibility settings via '{command[0]}'."
        return (
            False,
            "No system accessibility-settings tool found. Open your desktop's "
            "'Accessibility' / 'Universal Access' settings manually.",
        )
    except Exception as exc:  # never raise: report instead
        return False, f"Could not open accessibility settings: {exc}"
