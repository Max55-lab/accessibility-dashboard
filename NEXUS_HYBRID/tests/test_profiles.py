from __future__ import annotations
from sidro.core.profiles import ProfileStore, DEFAULTS


def test_profile_apply_sets_name_and_saves(tmp_path, monkeypatch):
    # isolate settings path by monkeypatching module function
    import sidro.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    store.apply_profile("Blind / low vision")
    assert store.data["profile"] == "Blind / low vision"
    assert store.data["large_text"] is True
    assert store.path.exists()


def test_defaults_present(tmp_path, monkeypatch):
    import sidro.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    for k in DEFAULTS:
        assert k in store.data


def test_profile_keeps_the_personal_language_and_camera_values(tmp_path, monkeypatch):
    import sidro.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    store.data["language"] = "Bosnian / Croatian / Serbian (BCS)"
    store.data["camera_dead_zone"] = 0.05
    store.data["dwell_seconds"] = 2.5
    store.apply_profile("Blind / low vision")
    assert store.data["language"].startswith("Bosnian")
    assert store.data["camera_dead_zone"] == 0.05
    assert store.data["dwell_seconds"] == 2.5


def test_bcs_profile_switches_the_language(tmp_path, monkeypatch):
    import sidro.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    store.apply_profile("BCS / Bosnian-Croatian-Serbian")
    assert store.data["language"].startswith("Bosnian")


def test_defaults_ask_for_a_gaze_token(tmp_path, monkeypatch):
    import sidro.core.profiles as p
    monkeypatch.setattr(p, "settings_path", lambda: tmp_path / "settings.json")
    store = ProfileStore()
    assert store.data["gaze_require_token"] is True
    assert store.data["language"] == "English"
