"""Guardrails for actions that control other people's applications.

Two protections live here:

1. **Destructive-action confirmation** -- phrases such as "delete everything"
   or "close without saving" require an explicit second confirmation before an
   action executor is allowed to run them.
2. **Emergency lock** -- one hotkey instantly prevents *all* further input
   injection and stops every module.  Undo still works while locked, so the
   user can recover from an accidental action.

The guard never imports Qt.  The GUI confirms by publishing
``safety.confirmed`` / ``safety.cancelled`` on the bus.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.event_bus import EventBus

#: Local-language and English patterns that deserve a confirmation step.
DESTRUCTIVE_PATTERNS: tuple[str, ...] = (
    r"\b(izbriši|obriši|briši|delete|remove)\b",
    r"\b(sve|everything|all)\b.*\b(izbriši|obriši|delete|remove|format)\b",
    r"\b(formatiraj|format disk|format)\b",
    r"\b(zatvori bez snimanja|close without saving|discard changes)\b",
    r"\b(poništi sve|undo all|reset all)\b",
    r"\b(izloguj|log out|shutdown|restart pc)\b",
)


class SafetyGuard:
    """Decides whether an action may be executed right now."""

    def __init__(self, bus: EventBus, settings: Optional[Dict[str, Any]] = None) -> None:
        self.bus = bus
        self.settings: Dict[str, Any] = dict(settings or {})
        self._pending: Optional[str] = None
        self._pending_retry: Optional[Callable[[], None]] = None
        self._locked = False
        self._lock = threading.RLock()
        self._compiled = tuple(re.compile(pattern, re.IGNORECASE) for pattern in DESTRUCTIVE_PATTERNS)
        # Allow/block policy and supervised mode are global, not per module.
        self.allowlist: List[str] = [str(x) for x in self.settings.get("allowlist", []) or []]
        self.blocklist: List[str] = [str(x) for x in self.settings.get("blocklist", []) or []]
        self.supervised = bool(self.settings.get("supervised", False))
        self._cross_modal: Optional[str] = None
        self._unsubscribe = (
            bus.subscribe("safety.confirmed", self._on_confirmed),
            bus.subscribe("safety.cancelled", self._on_cancelled),
            bus.subscribe("safety.lock", self._on_lock),
            bus.subscribe("safety.policy", self._on_policy),
            bus.subscribe("safety.cross_modal", self._on_cross_modal),
            bus.subscribe("safety.guest", self._on_guest),
        )

    # ------------------------------------------------------------------
    @property
    def locked(self) -> bool:
        with self._lock:
            return self._locked

    @property
    def pending(self) -> Optional[str]:
        with self._lock:
            return self._pending

    @property
    def confirmation_enabled(self) -> bool:
        return bool(self.settings.get("confirm_destructive", True))

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        if "allowlist" in settings:
            self.allowlist = [str(x) for x in settings.get("allowlist") or []]
        if "blocklist" in settings:
            self.blocklist = [str(x) for x in settings.get("blocklist") or []]
        if "supervised" in settings:
            self.supervised = bool(settings.get("supervised"))
        if not self.confirmation_enabled:
            with self._lock:
                self._pending = None
                self._pending_retry = None
                self._cross_modal = None

    def requires_confirmation(self, description: str) -> bool:
        """True when the description matches a dangerous pattern."""

        if self.supervised:
            # Supervised/guest mode always asks, even for ordinary actions.
            return True
        if not self.confirmation_enabled:
            return False
        return any(pattern.search(description or "") for pattern in self._compiled)

    # ------------------------------------------------------------------
    # Allow/block policy and guest / supervised modes (UC-09)
    # ------------------------------------------------------------------
    def set_policy(self, allowlist: Optional[List[str]] = None, blocklist: Optional[List[str]] = None, supervised: Optional[bool] = None) -> None:
        if allowlist is not None:
            self.allowlist = [str(x) for x in allowlist]
            self.settings["allowlist"] = self.allowlist
        if blocklist is not None:
            self.blocklist = [str(x) for x in blocklist]
            self.settings["blocklist"] = self.blocklist
        if supervised is not None:
            self.supervised = bool(supervised)
            self.settings["supervised"] = self.supervised
        self.bus.publish(
            "safety.policy_state",
            {
                "allowlist": list(self.allowlist),
                "blocklist": list(self.blocklist),
                "supervised": self.supervised,
            },
        )

    @staticmethod
    def _matches(patterns: List[str], description: str) -> bool:
        text = str(description or "").casefold()
        for raw in patterns:
            pattern = str(raw or "").strip().casefold()
            if not pattern:
                continue
            # A pattern may be a substring or a regular expression; substring
            # first keeps simple configuration intuitive.
            if pattern in text:
                return True
            try:
                if re.search(pattern, text):
                    return True
            except re.error:
                continue
        return False

    def is_blocked(self, description: str) -> bool:
        if self._matches(self.blocklist, description):
            return True
        return bool(self.allowlist) and not self._matches(self.allowlist, description)

    def request_cross_modal(self, description: str) -> bool:
        """Ask for a second input channel before a risky action.

        For example: voice says "delete", then the user presses a switch or
        dwells with gaze.  The second channel publishes ``safety.cross_modal``.
        """

        with self._lock:
            if self.locked or self.is_blocked(description):
                return False
            self._cross_modal = description
        self.bus.publish("safety.cross_modal_required", {"description": description})
        self.bus.publish("reader.say", {"text": f"Confirm with a second input: {description}."})
        return False

    def allow(self, description: str, retry: Optional[Callable[[], None]] = None) -> bool:
        """Gate an action.  Publishes a confirmation request when needed.

        ``retry`` is stored with the pending request so an explicit
        ``safety.confirmed`` event can execute the *original* action.  Without
        it the user would have to repeat a spoken command after confirming.
        """

        with self._lock:
            if self._locked:
                message = "Input is locked. Press the emergency-unlock hotkey first."
                self.bus.warning("Safety", message)
                self.bus.publish("reader.say", {"text": message, "critical": True})
                return False
            if self.is_blocked(description):
                message = f"Action is blocked by the local policy: {description}"
                self.bus.warning("Safety", message)
                self.bus.publish("reader.say", {"text": message, "critical": True})
                from core.redaction import safe_description as _safe_desc

                self.bus.publish("safety.blocked", {"description": _safe_desc(description)})
                return False
            if not self.requires_confirmation(description):
                return True
            if self._pending == description:
                # Second call from the retry itself: permission granted.
                self._pending = None
                self._pending_retry = None
                return True
            self._pending = description
            self._pending_retry = retry

        # Published payload is redacted for any typed content; matching +
        # pending/retry above used the original description.
        from core.redaction import safe_description

        self.bus.publish(
            "safety.confirm",
            {"description": safe_description(description), "action": "confirm_or_cancel"},
        )
        self.bus.publish("reader.say", {"text": f"Confirm: {description}. Say confirm or cancel."})
        return False

    def lock(self, locked: bool = True) -> None:
        with self._lock:
            self._locked = bool(locked)
            self._pending = None
            self._pending_retry = None
            # A stale cross-modal request must not confirm a later action.
            self._cross_modal = None
        message = "EMERGENCY STOP: all input injection is locked." if self._locked else "Input unlocked."
        self.bus.publish("safety.state", {"locked": self._locked, "message": message})
        self.bus.publish("reader.say", {"text": message})

    # ------------------------------------------------------------------
    def _on_confirmed(self, topic: str, payload: Any) -> None:
        with self._lock:
            retry = self._pending_retry
            description = self._pending
        if retry is None:
            with self._lock:
                self._pending = None
            return
        # Keep the pending marker until allow() sees the retried action, then
        # clear it in finally so an exception cannot leave the guard stuck.
        try:
            retry()
        finally:
            with self._lock:
                if self._pending == description:
                    self._pending = None
                    self._pending_retry = None

    def _on_cancelled(self, topic: str, payload: Any) -> None:
        with self._lock:
            self._pending = None
            self._pending_retry = None
            self._cross_modal = None
        self.bus.publish("reader.say", {"text": "Action cancelled."})

    def _on_lock(self, topic: str, payload: Any) -> None:
        locked = payload.get("locked") if isinstance(payload, dict) else payload
        self.lock(bool(locked) if locked is not None else not self.locked)

    def _on_policy(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.set_policy(
                payload.get("allowlist"),
                payload.get("blocklist"),
                payload.get("supervised"),
            )

    def _on_cross_modal(self, topic: str, payload: Any) -> None:
        """Second-channel confirmation from switch/gaze/keyboard.

        A second input channel can confirm either an explicitly requested
        cross-modal check (``request_cross_modal``) or an ordinary destructive
        action already waiting in ``allow``.  Adapters read ``guard.pending``
        and publish ``safety.cross_modal`` after a switch press or eye dwell.
        """

        with self._lock:
            description = self._cross_modal or self._pending
        if not description:
            return
        expected = payload.get("description") if isinstance(payload, dict) else None
        if expected and str(expected).casefold() != description.casefold():
            # A confirmation for a different action must not consume the
            # request that is still waiting for this one.
            return
        with self._lock:
            if self._cross_modal == description:
                self._cross_modal = None
        self.bus.publish("safety.confirmed", {"description": description, "source": "cross_modal"})

    def _on_guest(self, topic: str, payload: Any) -> None:
        guest = bool(payload.get("enabled")) if isinstance(payload, dict) else bool(payload)
        self.set_policy(supervised=True if guest else False)

    def export_policy(self, path: str | Path) -> None:
        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                {
                    "allowlist": self.allowlist,
                    "blocklist": self.blocklist,
                    "supervised": self.supervised,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
