from __future__ import annotations

from nexus_hybrid.core.dwell import DwellEngine


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def tick(self, seconds: float) -> None:
        self.now += seconds


def make_engine(**kwargs):
    clock = FakeClock()
    engine = DwellEngine(seconds=1.0, jitter_px=10, cooldown_s=0.0, clock=clock, **kwargs)
    return engine, clock


def test_steady_hover_becomes_click():
    engine, clock = make_engine()
    assert engine.update(100, 100).action == "hold"
    clock.tick(0.5)
    state = engine.update(101, 100)
    assert state.action == "hold"
    assert 0.4 < state.progress < 0.6
    clock.tick(0.5)
    assert engine.update(100, 100).action == "click"


def test_small_tremor_does_not_restart_timer():
    engine, clock = make_engine()
    engine.update(100, 100)
    clock.tick(0.6)
    engine.update(105, 108)  # 9.4 px away, inside the 10 px jitter allowance
    clock.tick(0.5)
    assert engine.update(103, 102).action == "click"


def test_big_movement_restarts_timer():
    engine, clock = make_engine()
    engine.update(100, 100)
    clock.tick(0.8)
    state = engine.update(160, 100)
    assert state.action == "hold"
    assert state.progress == 0.0
    clock.tick(0.5)
    assert engine.update(160, 100).action == "hold"


def test_click_needs_movement_to_rearm():
    engine, clock = make_engine()
    engine.update(100, 100)
    clock.tick(1.0)
    assert engine.update(100, 100).action == "click"

    # Hand resting still: no click storm.
    for _ in range(5):
        clock.tick(1.0)
        assert engine.update(100, 100).action == "hold"

    engine.update(200, 200)
    clock.tick(1.0)
    assert engine.update(200, 200).action == "click"


def test_reset_clears_hover():
    engine, clock = make_engine()
    engine.update(10, 10)
    clock.tick(0.9)
    engine.reset()
    clock.tick(0.9)
    assert engine.update(10, 10).action == "hold"
