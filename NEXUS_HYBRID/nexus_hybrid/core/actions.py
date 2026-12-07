from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SafetyGuard:
    """The two safety switches this app actually honours.

    ``locked`` stops every helper (panic lock). ``dry_run`` lets someone try the
    app while nothing is sent to other programs: clicks, keys and typing are
    suppressed by :class:`~nexus_hybrid.ui.pointer_assist.PointerAssist` and by
    the big keyboard.
    """

    locked: bool = False
    dry_run: bool = False
