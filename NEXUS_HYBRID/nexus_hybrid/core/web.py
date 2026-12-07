"""Turn typed text into an address or a search, and open it in the browser."""

from __future__ import annotations

import webbrowser
from urllib.parse import quote_plus

SEARCH_URL = "https://duckduckgo.com/?q={query}"


def address_url(text: str) -> str:
    """An address typed by a person, or "" when it is really a search phrase."""
    text = (text or "").strip()
    if not text or " " in text:
        return ""
    return text if "://" in text else "https://" + text


def search_url(query: str) -> str:
    query = " ".join((query or "").split())
    return SEARCH_URL.format(query=quote_plus(query)) if query else ""


def open_url(url: str) -> tuple[bool, str]:
    """Open the user's own browser; nothing is embedded or tracked here."""
    if not url:
        return False, "There is no address to open."
    try:
        webbrowser.open(url)
    except Exception as exc:
        return False, f"Could not open the browser: {exc}"
    return True, f"Opened {url}"
