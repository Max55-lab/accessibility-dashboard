from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ScanModel:
    """Single-switch scanning state (one key / one button advances the focus)."""

    count: int
    index: int = 0
    active: bool = False

    def __post_init__(self) -> None:
        self.count = max(0, int(self.count))
        self.index = 0 if self.count else -1

    def start(self) -> int:
        if self.count <= 0:
            self.active = False
            self.index = -1
            return -1
        self.active = True
        self.index = 0
        return self.index

    def stop(self) -> None:
        self.active = False

    def advance(self) -> int:
        if self.count <= 0:
            return -1
        self.index = (self.index + 1) % self.count
        return self.index

    def back(self) -> int:
        if self.count <= 0:
            return -1
        self.index = (self.index - 1) % self.count
        return self.index

    def select(self) -> int:
        """Return the highlighted item and stop scanning ("-1" if nothing)."""
        if self.count <= 0:
            return -1
        chosen = self.index
        self.active = False
        return chosen
