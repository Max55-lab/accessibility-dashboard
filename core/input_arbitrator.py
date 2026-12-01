"""Cross-modal input arbitration ("last input wins" with a small cooldown).

Eye dwell, voice commands and switch scanning can all request the *same*
physical action within milliseconds.  Without arbitration the dashboard may
click twice or scroll twice.  The rule here is intentionally simple and
explainable: two different input sources cannot trigger the same action inside
a short window; a repeated action from the same source is allowed (a user may
legitimately say "klikni" twice).

The arbitrator lives in the core so it works even when only one adapter is
enabled.  It is pure logic and is unit-tested with injected clocks.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional, Tuple


class InputArbitrator:
    """Suppresses duplicate actions arriving from different input channels."""

    def __init__(self, bus: Any, cooldown_ms: float = 250.0) -> None:
        self.bus = bus
        self.cooldown_ms = max(0.0, float(cooldown_ms))
        self._last: Dict[str, Tuple[str, float]] = {}

    def configure(self, cooldown_ms: float) -> None:
        self.cooldown_ms = max(0.0, float(cooldown_ms))

    def allow(self, source: str, action: str, now: Optional[float] = None) -> bool:
        if self.cooldown_ms <= 0:
            return True
        moment = now if now is not None else time.monotonic()
        key = str(action or "")
        previous = self._last.get(key)
        if previous is not None:
            last_source, last_time = previous
            if source != last_source and (moment - last_time) * 1000.0 < self.cooldown_ms:
                if self.bus is not None:
                    self.bus.publish(
                        "input.suppressed",
                        {
                            "source": source,
                            "action": key,
                            "previous": last_source,
                            "reason": "cooldown",
                        },
                    )
                return False
        self._last[key] = (source, moment)
        return True

    def clear(self) -> None:
        self._last.clear()
