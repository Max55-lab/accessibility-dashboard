from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sidro.core.snap import Target, best_target, build_targets
from sidro.platforms.base import AccessibleControl


def test_nearest_control_within_radius_wins():
    targets = [Target("OK", "Button", 500, 300), Target("Cancel", "Button", 560, 300)]
    assert best_target(510, 305, targets, 48).label == "OK"
    assert best_target(548, 305, targets, 48).label == "Cancel"
    assert best_target(0, 0, targets, 48) is None


def test_build_targets_uses_centre_and_skips_unusable_controls():
    controls = [
        AccessibleControl("OK", "Button", None, rect=(100, 100, 80, 40)),
        AccessibleControl("Doc", "Document", None, rect=(0, 0, 1900, 1000)),
        AccessibleControl("Huge", "Button", None, rect=(0, 0, 1000, 500)),
        AccessibleControl("Off", "Button", None, enabled=False, rect=(10, 10, 20, 20)),
        AccessibleControl("NoRect", "Button", None),
        AccessibleControl("Empty", "Text", None, rect=(5, 5, 40, 20)),
    ]
    targets = build_targets(controls, 1920, 1080, 1.0)
    assert [t.label for t in targets] == ["OK"]
    assert (targets[0].x, targets[0].y) == (140, 120)


def test_build_targets_converts_physical_pixels_to_logical():
    controls = [AccessibleControl("OK", "Button", None, rect=(200, 200, 200, 100))]
    target = build_targets(controls, 1920, 1080, 2.0)[0]
    assert (target.x, target.y) == (150, 125)


class _FakeSnapper:
    def __init__(self, target):
        self.target = target
        self.cleared = False

    def snap(self, x, y):
        target = self.target
        if target and abs(target.x - x) <= 60 and abs(target.y - y) <= 60:
            return target
        return None

    def refresh_async(self, *args, **kwargs):
        pass

    def clear(self):
        self.cleared = True


def test_head_gaze_snaps_onto_a_known_button(tmp_path, monkeypatch):
    import sidro.core.profiles as profiles
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtWidgets import QApplication

    from sidro.core.gaze import map_to_screen, virtual_desktop
    from sidro.ui.main_window import MainWindow

    settings = tmp_path / "settings.json"
    settings.write_text('{"global_shortcuts": false}', encoding="utf-8")
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win._announce = lambda *a, **k: None
    win._cue = lambda *a, **k: None
    win.pointer.start = lambda: (True, "")
    win.pointer.stop = lambda: None
    moved = []
    win.pointer.move_to = lambda x, y: (moved.append((x, y)), (True, ""))[1]

    rects = [
        (screen.geometry().x(), screen.geometry().y(), screen.geometry().width(), screen.geometry().height())
        for screen in QGuiApplication.screens()
    ]
    left, top, width, height = virtual_desktop(rects)
    offset_x, offset_y = map_to_screen(0.5, 0.5, width, height)
    centre_x, centre_y = left + offset_x, top + offset_y
    button = Target("Save", "Button", centre_x + 25, centre_y + 12)
    win.snapper = _FakeSnapper(button)

    class FakeTracker:
        # Starts stopped, like a real tracker that has not been started yet.
        running = False
        last_status = "Head: 0.50, 0.50"
        neutral = (0.5, 0.5)
        calibrated = True
        preview = None

        def start(self):
            self.running = True
            return True, "Camera 0 started."

        def stop(self):
            self.running = False

    win.camera_tracker = FakeTracker()
    win.camera_click.setChecked(True)
    try:
        win.toggle_camera_tracker()
        win._on_gaze(0.5, 0.5, False)
        assert moved, "the pointer should have been moved"
        assert moved[-1] == (button.x, button.y)
        assert "snapped to Save" in win.gaze_status.text()
    finally:
        win.close()
        app.processEvents()
