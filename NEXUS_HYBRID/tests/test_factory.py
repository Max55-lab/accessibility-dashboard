from __future__ import annotations
from nexus_hybrid.platforms.factory import create_adapter


def test_factory_returns_adapter_or_none():
    adapter = create_adapter()
    # On supported OS should return adapter object; on unknown may be None.
    if adapter is not None:
        ok, msg = adapter.availability()
        assert isinstance(ok, bool)
        assert isinstance(msg, str) and msg
