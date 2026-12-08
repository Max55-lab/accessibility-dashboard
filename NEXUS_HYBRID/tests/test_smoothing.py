"""The 1-euro filter must be calm at rest and quick on a real movement."""

from __future__ import annotations

import random

from sidro.core.smoothing import OneEuroFilter

DT = 1.0 / 30.0


def _ema(samples, alpha):
    out = []
    value = None
    for sample in samples:
        value = sample if value is None else value * (1 - alpha) + sample * alpha
        out.append(value)
    return out


def _spread(values):
    mean = sum(values) / len(values)
    return max(abs(v - mean) for v in values)


def test_a_still_head_passes_through_unchanged():
    f = OneEuroFilter()
    result = 0.0
    for _ in range(20):
        result = f(0.42, DT)
    assert abs(result - 0.42) < 1e-9


def test_small_jitter_at_rest_is_damped():
    rnd = random.Random(7)
    samples = [0.5 + rnd.uniform(-0.004, 0.004) for _ in range(90)]
    f = OneEuroFilter(min_cutoff=0.84)
    smoothed = [f(v, DT) for v in samples]
    assert _spread(smoothed[20:]) < _spread(samples[20:]) * 0.5


def test_a_moving_head_lags_less_than_the_old_exponential_average():
    samples = [0.5 * i / 30.0 for i in range(31)]  # a slow, steady head turn
    f = OneEuroFilter(min_cutoff=0.84)
    smoothed = [f(v, DT) for v in samples]
    averaged = _ema(samples, 0.3)  # the smoothing this replaced
    assert abs(smoothed[-1] - samples[-1]) < abs(averaged[-1] - samples[-1])


def test_a_wild_jump_is_damped_in_its_first_frame():
    f = OneEuroFilter(min_cutoff=0.84)
    for _ in range(30):
        f(0.5, DT)
    jumped = f(0.9, DT)
    assert 0.5 < jumped < 0.9  # moves towards the new value, not straight to it


def test_the_filter_restarts_after_reset():
    f = OneEuroFilter()
    f(0.1, DT)
    f(0.9, DT)
    f.reset(0.4)
    assert abs(f(0.4, DT) - 0.4) < 1e-9
