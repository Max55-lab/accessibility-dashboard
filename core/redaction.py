"""Redaction of sensitive data before it is *persisted* or logged.

Spec-driven privacy rule: local logs must not contain typed secrets, speech
transcripts, raw audio/screen content or credentials.  This is applied at the
persistence boundary (``core.audit_log``) and to the published confirmation
payloads; in-memory use for safety matching is unaffected, and local speech
back to the user is unaffected.  Nothing here weakens safety: matching on the
original description happens before redaction.
"""

from __future__ import annotations

import re
from typing import Any, Dict

# Keys whose values are sensitive; redacted wherever they appear.
SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "secret",
        "secrets",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "apikey",
        "access_key",
        "private_key",
        "client_secret",
        "credential",
        "credentials",
        "otp",
        "pin",
        "cvv",
        "card",
        "card_number",
        "cardnumber",
        "recovery",
        "recovery_key",
        "text",
        "transcript",
        "speech",
        "audio",
        "raw_audio",
        "screen",
        "screen_content",
        "form_value",
        "form_values",
        "form_value_raw",
        "value_raw",
    }
)

REDACTED = "<redacted>"

# Auto-generated typed-content descriptions, e.g. "Type <first 40 chars>".
_TYPE_DESCRIPTION_RE = re.compile(r"^\s*Type\b\s*.*", re.IGNORECASE)


def safe_description(description: str) -> str:
    """Strip typed content from an auto ``Type <text>`` description."""

    text = str(description or "")
    if _TYPE_DESCRIPTION_RE.match(text):
        return "Type " + REDACTED
    return text


def redact(obj: Any, _key: str = "") -> Any:
    """Recursively redact sensitive keys; safe for JSON-ish structures."""

    if _key.lower() in SENSITIVE_KEYS:
        return REDACTED
    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for key, value in obj.items():
            k = str(key)
            if k.lower() in SENSITIVE_KEYS:
                out[k] = REDACTED
            elif k.lower() == "description":
                out[k] = safe_description(str(value))
            else:
                out[k] = redact(value, k)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact(item) for item in obj]
    return obj
