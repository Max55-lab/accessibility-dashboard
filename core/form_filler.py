"""Label-driven form filler driven by a local JSON file.

The dashboard never hardcodes a form, an application or a field order.  It reads
the *current* accessibility tree and matches the visible/accessible labels
against a local dictionary such as::

    {
      "Ime": "Ana",
      "Prezime": "Horvat",
      "E-mail": "ana@example.org"
    }

No value is ever sent anywhere; the filler only publishes intents on the bus.
The user must review the filled form before submitting it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.event_bus import EventBus


def normalize_label(text: Any) -> str:
    """Normalise labels so 'E-mail:', 'E mail' and 'eMail' match reasonably."""

    value = str(text or "").replace("_", " ").strip().casefold()
    value = re.sub(r"[\s:]+", " ", value)
    return value.strip(":*- ")


def _match_key(text: Any) -> str:
    """Comparison key that also treats hyphens as word separators.

    ``normalize_label`` keeps ``E-mail`` and ``E mail`` distinct (its public
    output is asserted in tests), but for *matching* they mean the same field.
    """

    value = normalize_label(text).replace("-", " ")
    return re.sub(r"\s+", " ", value).strip()


class FormFiller:
    """Matches saved values to controls found in the active UI tree."""

    def __init__(self, bus: EventBus, path: str = "assets/form_values.json") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self.values: Dict[str, str] = self._load()
        self._tree: List[Dict[str, Any]] = []
        self._unsubscribe = (
            bus.subscribe("ui.tree", self._on_tree),
            bus.subscribe("form.fill", self._on_fill),
            bus.subscribe("form.value.set", self._on_set_value),
        )

    # ------------------------------------------------------------------
    def _load(self) -> Dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.values, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self.bus.warning("Form filler", f"Could not save form values: {exc}")

    def set_value(self, label: str, value: str, persist: bool = True) -> None:
        label = str(label or "").strip()
        if not label:
            return
        self.values[label] = str(value)
        if persist:
            self.save()

    def clear(self) -> None:
        self.values.clear()
        self.save()
        self._tree = []

    def update_tree(self, elements: List[Dict[str, Any]]) -> None:
        self._tree = [dict(item) for item in elements if isinstance(item, dict)]

    def _saved_value(self, label: str) -> Optional[str]:
        """Look up a saved value, tolerating ``E-mail`` vs ``E mail`` spelling."""

        if label in self.values:
            return self.values[label]
        key = _match_key(label)
        for saved, value in self.values.items():
            if _match_key(saved) == key:
                return value
        return None

    def match(self, label: str) -> Optional[Tuple[Dict[str, Any], str]]:
        """Return (control, value) for the closest saved label."""

        needle = _match_key(label)
        if not needle:
            return None
        # Only saved fields can be filled; never raise ``KeyError`` for a
        # caller-supplied spelling that merely normalises to a saved key.
        value = self._saved_value(label)
        if value is None:
            return None
        for control in self._tree:
            name = _match_key(control.get("label") or control.get("name"))
            if name and name == needle:
                return control, value
        for control in self._tree:
            name = _match_key(control.get("label") or control.get("name"))
            if name and (name in needle or needle in name):
                return control, value
        return None

    def fill(self, only: Optional[List[str]] = None) -> int:
        """Type each saved value into its matched control.

        Matching uses the control's accessible name; activation/typing goes
        through ``ui.invoke`` and ``action.execute`` so the global safety gate,
        dry-run and undo history still apply.
        """

        if not self._tree:
            self.bus.publish("ui.tree.request", {})
            self.bus.warning("Form filler", "No UI tree yet; try again after the tree is loaded.")
            return 0
        selected = only if only else list(self.values)
        filled = 0
        for label in selected:
            if label not in self.values:
                continue
            found = self.match(label)
            if found is None:
                continue
            control, value = found
            name = str(control.get("label") or control.get("name") or label)
            self.bus.publish("ui.invoke", {"name": name})
            self.bus.publish(
                "action.execute",
                {
                    "kind": "type",
                    "module": "form_filler",
                    "kwargs": {"text": value, "description": f"Fill {name}"},
                },
            )
            filled += 1
        self.bus.publish("form.filled", {"count": filled, "labels": list(selected)})
        self.bus.publish("reader.say", {"text": f"Filled {filled} fields. Review before submitting."})
        return filled

    def suggestions(self) -> List[str]:
        """Saved labels not yet present in the current tree."""

        present = {_match_key(c.get("label") or c.get("name")) for c in self._tree}
        return [label for label in self.values if _match_key(label) not in present]

    # ------------------------------------------------------------------
    def _on_tree(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.update_tree(list(payload.get("elements", []) or []))

    def _on_fill(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            only = payload.get("labels")
            self.fill(list(only) if isinstance(only, list) else None)
        else:
            self.fill()

    def _on_set_value(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.set_value(str(payload.get("label", "")), str(payload.get("value", "")))

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
