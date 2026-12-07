from __future__ import annotations

from nexus_hybrid.core.scanning import ScanModel


def test_scan_wraps_around():
    model = ScanModel(3)
    assert model.start() == 0
    assert model.advance() == 1
    assert model.advance() == 2
    assert model.advance() == 0
    assert model.back() == 2


def test_select_stops_and_returns_index():
    model = ScanModel(3)
    model.start()
    model.advance()
    assert model.select() == 1
    assert model.active is False


def test_empty_scan_is_safe():
    model = ScanModel(0)
    assert model.start() == -1
    assert model.advance() == -1
    assert model.back() == -1
    assert model.select() == -1
