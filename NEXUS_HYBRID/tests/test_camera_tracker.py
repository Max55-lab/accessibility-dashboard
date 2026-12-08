from __future__ import annotations

import os
import sys
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _fake_cv2(face_box=(120, 100, 80, 80), has_face=True, working_backends=None):
    """A stand-in cv2. ``working_backends=None`` means every backend gives frames."""
    mod = types.ModuleType("cv2")
    mod.__version__ = "4.10.0"

    class CascadeClassifier:
        def __init__(self, _path):
            pass

        def empty(self):
            return False

        def detectMultiScale(self, *args, **kwargs):
            return [face_box] if has_face else []

    mod.CascadeClassifier = CascadeClassifier

    class _Data:
        haarcascades = "/fake/haarcascades/"

    mod.data = _Data()

    calls = []

    class _Cap:
        def __init__(self, index, backend=None):
            self.index = index
            self.backend = backend
            self._opened = True
            calls.append(backend)

        def isOpened(self):
            return self._opened

        def set(self, *args, **kwargs):
            pass

        def read(self):
            import numpy as np

            if working_backends is not None and self.backend not in working_backends:
                return False, None
            return True, np.zeros((480, 640, 3), dtype="uint8")

        def release(self):
            pass

    mod.VideoCapture = _Cap
    mod._calls = calls

    # constants
    mod.CAP_DSHOW = 700
    mod.CAP_MSMF = 1400
    mod.CAP_ANY = 0
    mod.COLOR_BGR2GRAY = 6
    mod.CAP_PROP_FRAME_WIDTH = 3
    mod.CAP_PROP_FRAME_HEIGHT = 4
    mod.CAP_PROP_FPS = 5
    mod.CAP_PROP_BUFFERSIZE = 6

    mod.COLOR_BGR2RGB = 4

    def cvtColor(frame, code=6):
        import numpy as np

        if code == mod.COLOR_BGR2RGB:
            height, width = frame.shape[:2]
            return np.zeros((height, width, 3), dtype="uint8")
        return np.zeros((480, 640), dtype="uint8")

    mod.cvtColor = cvtColor

    class _Clahe:
        def apply(self, gray):
            return gray

    def createCLAHE(**kwargs):
        return _Clahe()

    mod.createCLAHE = createCLAHE

    def flip(img, _code=1):
        return img

    mod.flip = flip

    def resize(img, size):
        import numpy as np

        if len(getattr(img, "shape", ())) == 3:
            return np.zeros((size[1], size[0], img.shape[2]), dtype="uint8")
        return np.zeros((size[1], size[0]), dtype="uint8")

    mod.resize = resize
    return mod


def test_camera_tracker_start_and_stop(monkeypatch):
    fake = _fake_cv2()
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    seen = []
    tracker = CameraHeadTracker(lambda x, y, px: seen.append((x, y, px)), camera_index=2)
    ok, msg = tracker.start()
    assert ok is True
    assert tracker.running is True
    assert "Camera 2 started" in msg
    assert tracker.last_status == msg

    time.sleep(0.2)
    assert tracker.calibrated is True
    assert tracker.neutral is not None

    tracker.stop()
    assert tracker.running is False
    assert tracker.last_status == "Camera tracker stopped."


def test_camera_tracker_calibrate(monkeypatch):
    fake = _fake_cv2()
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(lambda *a: None)
    ok, msg = tracker.start()
    assert ok is True
    time.sleep(0.2)
    assert tracker.calibrated is True

    ok, msg = tracker.calibrate()
    assert ok is True
    assert "Calibrating" in msg
    assert tracker.calibrated is False
    assert tracker.neutral is None

    time.sleep(0.3)
    assert tracker.calibrated is True
    assert tracker.neutral is not None

    tracker.stop()


def test_camera_tracker_skips_a_backend_that_sends_no_frames(monkeypatch):
    """A backend that opens but never delivers must not be accepted."""
    preferred = 700 if sys.platform.startswith("win") else 0  # CAP_DSHOW / CAP_ANY
    fake = _fake_cv2(working_backends=(preferred,))
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(lambda *a: None)
    ok, msg = tracker.start()
    assert ok is True
    assert fake._calls[0] == preferred  # the first backend is tried first
    time.sleep(0.2)
    assert tracker.neutral is not None
    tracker.stop()


def test_camera_tracker_reports_when_camera_sends_no_picture(monkeypatch):
    fake = _fake_cv2(working_backends=())
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(lambda *a: None)
    ok, msg = tracker.start()
    assert ok is False
    assert "Could not get a picture" in msg
    assert tracker.running is False


def test_camera_tracker_publishes_preview_with_face_box(monkeypatch):
    fake = _fake_cv2()
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(lambda *a: None)
    ok, _ = tracker.start()
    assert ok is True

    deadline = time.time() + 5.0
    while time.time() < deadline:
        preview = tracker.preview
        if preview and preview.get("face"):
            break
        time.sleep(0.05)

    preview = tracker.preview
    assert preview is not None
    assert preview["width"] == CameraHeadTracker.PREVIEW_WIDTH
    assert len(preview["data"]) == preview["width"] * preview["height"] * 3
    x, y, w, h = preview["face"]
    assert w > 0 and h > 0
    assert 0 <= x <= preview["width"]
    assert 0 <= y <= preview["height"]

    tracker.stop()
    assert tracker.preview is None


def test_camera_preview_widget_accepts_a_frame_and_clears():
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.camera_preview import IDLE_TEXT, CameraPreview

    app = QApplication.instance() or QApplication([])
    widget = CameraPreview()
    try:
        widget.resize(300, 225)
        payload = {
            "data": bytes(4 * 3 * 3),
            "width": 4,
            "height": 3,
            "face": (1.0, 0.5, 2.0, 2.0),
            "neutral": (2.0, 1.5),
        }
        widget.update_preview(payload)
        assert widget._image is not None
        assert widget.grab().isNull() is False

        widget.clear()
        assert widget._image is None
        assert widget._message == IDLE_TEXT
    finally:
        widget.deleteLater()
        app.processEvents()


def test_camera_tracker_no_face_reports_status(monkeypatch):
    fake = _fake_cv2(has_face=False)
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(lambda *a: None)
    ok, msg = tracker.start()
    assert ok is True
    time.sleep(1.5)
    assert "No face detected" in tracker.last_status
    tracker.stop()


def test_head_to_screen_mirrored_mapping():
    from sidro.core.camera_tracker import CameraHeadTracker

    # Mirrored (default): a face moving left in the frame (head moved right)
    # must move the pointer to the right.
    tracker = CameraHeadTracker(
        lambda *a: None, invert_x=True, gain=2.0, smoothing=0.0, dead_zone=0.0
    )
    tracker.set_neutral(0.5, 0.5)
    x, _ = tracker._head_to_screen(0.4, 0.5)
    assert x > 0.5
    x, _ = tracker._head_to_screen(0.6, 0.5)
    assert x < 0.5

    # Without mirroring the direction flips.
    plain = CameraHeadTracker(
        lambda *a: None, invert_x=False, gain=2.0, smoothing=0.0, dead_zone=0.0
    )
    plain.set_neutral(0.5, 0.5)
    x, _ = plain._head_to_screen(0.4, 0.5)
    assert x < 0.5

    # Un-calibrated tracker always centres.
    uncal = CameraHeadTracker(lambda *a: None)
    assert uncal._head_to_screen(0.1, 0.9) == (0.5, 0.5)

    # Clamping keeps the result inside 0..1.
    x, y = tracker._head_to_screen(0.0, 0.0)
    assert 0.0 <= x <= 1.0
    assert 0.0 <= y <= 1.0


def test_head_to_screen_dead_zone():
    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(
        lambda *a: None, invert_x=True, gain=2.0, smoothing=0.0, dead_zone=0.1
    )
    tracker.set_neutral(0.5, 0.5)
    # A tiny movement inside the dead zone keeps the pointer centred.
    x, y = tracker._head_to_screen(0.48, 0.52)
    assert x == 0.5
    assert y == 0.5


def test_on_gaze_shows_head_tracking_text_while_camera_runs(tmp_path, monkeypatch):
    import sidro.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.main_window import MainWindow

    settings = tmp_path / "settings.json"
    settings.write_text('{"global_shortcuts": false}', encoding="utf-8")
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.pointer.move_to = lambda sx, sy: (True, "")

    class FakeTracker:
        running = True

        def stop(self):
            self.running = False

    win.camera_tracker = FakeTracker()
    try:
        win._on_gaze(0.4, 0.6, False)
        assert win.gaze_status.text().startswith("Head tracking:")
    finally:
        win.close()
        app.processEvents()


def test_on_gaze_shows_tracker_count_without_camera(tmp_path, monkeypatch):
    import sidro.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.main_window import MainWindow

    settings = tmp_path / "settings.json"
    settings.write_text('{"global_shortcuts": false}', encoding="utf-8")
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.pointer.move_to = lambda sx, sy: (True, "")

    class FakeTracker:
        running = False

        def stop(self):
            pass

    win.camera_tracker = FakeTracker()
    win.gaze = type("G", (), {"clients": 0, "running": False})()
    try:
        win._on_gaze(0.25, 0.75, False)
        assert win.gaze_status.text().startswith("Gaze input:")
        assert "0 tracker connected" in win.gaze_status.text()
    finally:
        win.close()
        app.processEvents()


class _WindowFixture:
    """Build a MainWindow with the mouse and sound stubbed out."""

    def __init__(self, tmp_path, monkeypatch):
        import sidro.core.profiles as profiles
        from PyQt6.QtWidgets import QApplication

        from sidro.ui.main_window import MainWindow

        settings = tmp_path / "settings.json"
        settings.write_text('{"global_shortcuts": false}', encoding="utf-8")
        monkeypatch.setattr(profiles, "settings_path", lambda: settings)
        self.app = QApplication.instance() or QApplication([])
        self.win = MainWindow()
        self.win._announce = lambda *a, **k: None
        self.win._cue = lambda *a, **k: None
        self.win.pointer.start = lambda: (True, "")
        self.win.pointer.stop = lambda: None
        self.win.pointer.move_to = lambda x, y: (True, "")

    def fake_tracker(self):
        class FakeTracker:
            running = False
            last_status = ""
            neutral = None
            calibrated = False
            preview = None

            def start(self):
                self.running = True
                return True, "Camera 0 started."

            def stop(self):
                self.running = False

        self.win.camera_tracker = FakeTracker()
        return self.win.camera_tracker

    def close(self):
        self.win.close()
        self.app.processEvents()


def test_a_still_head_becomes_a_real_click(tmp_path, monkeypatch):
    """The whole loop: camera moves the pointer, held still it clicks."""
    fixture = _WindowFixture(tmp_path, monkeypatch)
    win = fixture.win
    clicks = []
    win.pointer.click = lambda: (True, "clicked") if not clicks.append(1) else (True, "")
    win.dwell.seconds = 0.15
    fixture.fake_tracker()
    win.camera_click.setChecked(True)
    try:
        win.toggle_camera_tracker()
        assert win.dwell_on is True
        for _ in range(60):
            win._on_gaze(0.5, 0.5, False)
            win._dwell_tick()
            time.sleep(0.02)
            if clicks:
                break
        assert clicks, "a steady head position should have clicked"
    finally:
        fixture.close()


def test_click_for_me_already_on_keeps_its_own_setting(tmp_path, monkeypatch):
    fixture = _WindowFixture(tmp_path, monkeypatch)
    win = fixture.win
    fixture.fake_tracker()
    win.camera_click.setChecked(True)
    try:
        win.start_dwell()
        original = win.dwell.jitter_px
        win.toggle_camera_tracker()
        assert win.dwell_on is True
        assert win.dwell.jitter_px >= 55  # widened for head noise
        win.toggle_camera_tracker()
        assert win.dwell_on is True  # the user had it on before the camera
        assert win.dwell.jitter_px == original
    finally:
        fixture.close()


def test_losing_the_face_cancels_a_half_finished_click(tmp_path, monkeypatch):
    fixture = _WindowFixture(tmp_path, monkeypatch)
    win = fixture.win
    tracker = fixture.fake_tracker()
    tracker.running = True
    tracker.last_status = "No face detected. Move into view of the camera / improve lighting."
    try:
        win.start_dwell()
        win.dwell.update(400, 400)
        assert win.dwell._anchor is not None
        win._poll_camera_status()
        assert win.dwell._anchor is None
    finally:
        fixture.close()


def test_starting_the_camera_turns_clicking_on_and_stopping_turns_it_off(tmp_path, monkeypatch):
    import sidro.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.main_window import MainWindow

    settings = tmp_path / "settings.json"
    settings.write_text('{"global_shortcuts": false}', encoding="utf-8")
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win._announce = lambda *a, **k: None
    win.pointer.start = lambda: (True, "")
    win.pointer.stop = lambda: None
    win.pointer.move_to = lambda x, y: (True, "")

    class FakeTracker:
        running = False
        last_status = ""
        neutral = None
        calibrated = False

        def start(self):
            self.running = True
            return True, "Camera 0 started."

        def stop(self):
            self.running = False

    win.camera_tracker = FakeTracker()
    win.camera_click.setChecked(True)
    jitter_before = win.dwell.jitter_px
    try:
        win.toggle_camera_tracker()
        assert win.dwell_on is True
        assert win.dwell.jitter_px >= 55  # head noise needs a wider tolerance
        win.toggle_camera_tracker()
        assert win.dwell_on is False
        assert win.dwell.jitter_px == jitter_before
    finally:
        win.close()
        app.processEvents()


def _with_optical_flow(mod, shift=(2.0, 1.0), points=None):
    """Teach a fake cv2 to pick and follow points, so the flow path can run."""
    import numpy as np

    picked = points or [
        (180, 160),
        (190, 170),
        (200, 180),
        (210, 190),
        (220, 200),
        (230, 210),
    ]

    def goodFeaturesToTrack(*args, **kwargs):
        return np.asarray(picked, dtype="float32").reshape(-1, 1, 2)

    def calcOpticalFlowPyrLK(_prev, _cur, pts, *args, **kwargs):
        moved = np.asarray(pts, dtype="float32").reshape(-1, 2) + np.asarray(
            shift, dtype="float32"
        )
        status = np.ones((moved.shape[0], 1), dtype="uint8")
        return moved.reshape(-1, 1, 2), status, None

    mod.goodFeaturesToTrack = goodFeaturesToTrack
    mod.calcOpticalFlowPyrLK = calcOpticalFlowPyrLK
    return mod


def test_the_face_is_followed_between_detections():
    import numpy as np

    from sidro.core.camera_tracker import CameraHeadTracker

    fake = _with_optical_flow(_fake_cv2())
    tracker = CameraHeadTracker(lambda *a: None)
    tracker._cascades = [fake.CascadeClassifier("cascade.xml")]
    gray = np.zeros((480, 640), dtype="uint8")

    box = tracker._search_faces(fake, gray, 640, 480)
    assert box is not None
    tracker._prev_gray = gray
    tracker._start_tracking(fake, gray, box)
    assert tracker._track_points is not None

    moved = tracker._follow_face(fake, gray)
    assert moved is not None
    assert abs(moved[0] - box[0] - 2.0) < 0.001
    assert abs(moved[1] - box[1] - 1.0) < 0.001
    assert moved[2:] == box[2:]

    # A full search is due again after DETECT_EVERY followed frames.
    tracker._frames_since_detect = CameraHeadTracker.DETECT_EVERY
    assert tracker._follow_face(fake, gray) is None


def test_flow_is_abandoned_when_it_loses_the_face():
    import numpy as np

    from sidro.core.camera_tracker import CameraHeadTracker

    fake = _with_optical_flow(_fake_cv2())

    def lost_flow(_prev, _cur, pts, *args, **kwargs):
        moved = np.asarray(pts, dtype="float32")
        status = np.zeros((moved.reshape(-1, 2).shape[0], 1), dtype="uint8")
        return moved, status, None

    fake.calcOpticalFlowPyrLK = lost_flow
    tracker = CameraHeadTracker(lambda *a: None)
    tracker._cascades = [fake.CascadeClassifier("cascade.xml")]
    gray = np.zeros((480, 640), dtype="uint8")
    tracker._prev_gray = gray
    tracker._start_tracking(fake, gray, (160, 130, 100, 100))
    assert tracker._track_points is not None
    assert tracker._follow_face(fake, gray) is None


def test_without_optical_flow_the_tracker_still_finds_the_face(monkeypatch):
    """A cv2 without flow support must fall back to detecting every frame."""
    fake = _fake_cv2()
    monkeypatch.setitem(sys.modules, "cv2", fake)

    from sidro.core.camera_tracker import CameraHeadTracker

    tracker = CameraHeadTracker(lambda *a: None)
    ok, _ = tracker.start()
    assert ok is True
    time.sleep(0.3)
    assert tracker.calibrated is True
    tracker.stop()
