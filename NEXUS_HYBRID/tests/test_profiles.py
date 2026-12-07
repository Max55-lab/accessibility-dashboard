from __future__ import annotations
from nexus_hybrid.core.profiles import ProfileStore, DEFAULTS


def test_profile_apply_sets_name_and_saves(tmp_path, monkeypatch):
    # isolate settings path by monkeypatching module function
    import nexus_hybrid.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    store.apply_profile("Blind / low vision")
    assert store.data["profile"] == "Blind / low vision"
    assert store.data["large_text"] is True
    assert store.path.exists()


def test_defaults_present(tmp_path, monkeypatch):
    import nexus_hybrid.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    for k in DEFAULTS:
        assert k in store.data
