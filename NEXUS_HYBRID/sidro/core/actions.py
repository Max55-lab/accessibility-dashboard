from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

UndoFn = Callable[[], Tuple[bool, str]]


@dataclass
class ActionRecord:
    """One thing a helper did to another application.

    ``undo`` is optional on purpose: a click cannot be taken back, but an app
    launch or a window switch can return the user to where they were. Keeping
    both kinds in one journal is what lets the window say exactly what happened.
    """

    label: str
    detail: str = ""
    undo: Optional[UndoFn] = None
    at: float = field(default_factory=time.time)

    def describe(self) -> str:
        clock = time.strftime("%H:%M:%S", time.localtime(self.at))
        text = self.label if not self.detail else f"{self.label}: {self.detail}"
        return f"{clock}  {text}"


@dataclass
class SafetyGuard:
    """The two safety switches this app actually honours, plus the journal.

    ``locked`` stops every helper (panic lock). ``dry_run`` lets someone try the
    app while nothing is sent to other programs: clicks, keys and typing are
    suppressed by :class:`~sidro.ui.pointer_assist.PointerAssist` and by
    the big keyboard.

    The guard also keeps the last few actions in a small journal. The window
    shows the newest one and offers a single Undo when the action has a safe
    inverse.
    """

    locked: bool = False
    dry_run: bool = False
    journal: List[ActionRecord] = field(default_factory=list)
    max_journal: int = 12

    # ------------------------------------------------------------------
    # Journal
    # ------------------------------------------------------------------
    def record(self, label: str, detail: str = "", undo: Optional[UndoFn] = None) -> ActionRecord:
        """Remember one action. Never raises and never performs the action."""

        record = ActionRecord(label=str(label), detail=str(detail), undo=undo)
        self.journal.append(record)
        limit = max(1, int(self.max_journal))
        if len(self.journal) > limit:
            del self.journal[: len(self.journal) - limit]
        return record

    def last(self) -> Optional[ActionRecord]:
        return self.journal[-1] if self.journal else None

    def last_undoable(self) -> Optional[ActionRecord]:
        for record in reversed(self.journal):
            if record.undo is not None:
                return record
        return None

    def undo_last(self) -> Tuple[Optional[ActionRecord], str]:
        """Run the newest undo callback and drop that record on success.

        Failures keep the record so the user can try again (for example after
        granting an OS permission).
        """

        for index in range(len(self.journal) - 1, -1, -1):
            record = self.journal[index]
            if record.undo is None:
                continue
            try:
                ok, message = record.undo()
            except Exception as exc:  # an undo must never crash the window
                return record, f"Undo failed: {exc}"
            if ok:
                del self.journal[index]
                return record, message or "Undone."
            return record, message or "Undo failed."
        return None, "There is nothing to undo yet."

    def clear_journal(self) -> None:
        self.journal.clear()
