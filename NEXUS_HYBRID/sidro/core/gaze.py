"""Local bridge for eye/head trackers and other pointing devices.

Any device or program that can open a TCP connection to 127.0.0.1 and send one
JSON object per line can drive the pointer:

    {"x": 0.42, "y": 0.63}        normalized, 0..1 of the screen
    {"x": 820, "y": 410, "px": true}

Pupil Labs, Tobii bridges, open-source gaze demos, head mice and custom scripts
can all feed this without a vendor SDK.
"""

from __future__ import annotations

import json
import socket
import threading
from typing import Callable, Iterable, Optional, Tuple


def map_to_screen(nx: float, ny: float, width: int, height: int) -> Tuple[int, int]:
    nx = 0.0 if nx < 0 else 1.0 if nx > 1 else float(nx)
    ny = 0.0 if ny < 0 else 1.0 if ny > 1 else float(ny)
    x = int(round(nx * max(0, width - 1)))
    y = int(round(ny * max(0, height - 1)))
    return x, y


def virtual_desktop(rects: Iterable[Tuple[int, int, int, int]]) -> Tuple[int, int, int, int]:
    """The whole desktop as (left, top, width, height) across every monitor."""
    usable = [(int(x), int(y), int(w), int(h)) for x, y, w, h in rects if int(w) > 0 and int(h) > 0]
    if not usable:
        return (0, 0, 1, 1)
    left = min(r[0] for r in usable)
    top = min(r[1] for r in usable)
    right = max(r[0] + r[2] for r in usable)
    bottom = max(r[1] + r[3] for r in usable)
    return (left, top, max(1, right - left), max(1, bottom - top))


class GazeServer:
    """TCP server that accepts gaze coordinates from a local tracker.

    ``token`` is optional. When it is set, a client must send it once before
    any coordinates are accepted::

        {"token": "a1b2c3d4"}
        {"x": 0.5, "y": 0.4}

    The window enables a token by default so another local program cannot drive
    the pointer (and, with Click for me on, click) behind the user's back.
    Tests and simple bridges can leave it empty.
    """

    def __init__(
        self,
        on_gaze: Callable[[float, float, bool], None],
        host: str = "127.0.0.1",
        port: int = 8777,
        token: str = "",
    ) -> None:
        self.on_gaze = on_gaze
        self.host = host
        self.port = port
        self.token = str(token or "")
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._clients = 0
        self._clients_lock = threading.Lock()
        self.last_error = ""
        self.last_payload: Optional[dict] = None

    @property
    def running(self) -> bool:
        return self._sock is not None

    @property
    def clients(self) -> int:
        """Trackers currently connected."""
        with self._clients_lock:
            return self._clients

    def start(self) -> Tuple[bool, str]:
        if self._sock is not None:
            return True, f"Gaze bridge already listening on {self.host}:{self.port}"
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self.host, self.port))
            sock.listen(4)
            sock.settimeout(0.4)
        except Exception as exc:
            return False, f"Could not start the gaze bridge: {exc}"
        self._sock = sock
        self.port = sock.getsockname()[1]
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        suffix = " (a token is required)" if self.token else ""
        return True, f"Listening for gaze data on {self.host}:{self.port}{suffix}"

    def stop(self) -> None:
        self._stop.set()
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=1.0)
        with self._clients_lock:
            self._clients = 0

    # ---- worker ----
    def _serve(self) -> None:
        while not self._stop.is_set():
            sock = self._sock
            if sock is None:
                return
            try:
                conn, _addr = sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        buffer = b""
        authorised = not self.token
        with self._clients_lock:
            self._clients += 1
        try:
            with conn:
                conn.settimeout(30.0)
                while not self._stop.is_set():
                    try:
                        chunk = conn.recv(4096)
                    except Exception:
                        break
                    if not chunk:
                        break
                    buffer += chunk
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        state = self._handle_line(line, authorised)
                        if state is None:
                            return
                        authorised = state
        finally:
            with self._clients_lock:
                self._clients = max(0, self._clients - 1)

    def _handle_line(self, line: bytes, authorised: bool) -> Optional[bool]:
        """Process one line; ``None`` means the connection must be closed."""

        text = line.decode("utf-8", errors="replace").strip()
        if not text:
            return authorised
        try:
            payload = json.loads(text)
        except Exception as exc:
            self.last_error = f"Bad gaze line: {exc}"
            return authorised
        if not isinstance(payload, dict):
            self.last_error = "Bad gaze line: expected a JSON object"
            return authorised
        if self.token and not authorised:
            if str(payload.get("token", "")) != self.token:
                self.last_error = "Rejected a gaze client with a missing or wrong token."
                return None
            authorised = True
            if "x" not in payload or "y" not in payload:
                return True  # token-only handshake, wait for the first point
        self._emit_payload(payload)
        return authorised

    def _emit(self, line: bytes) -> None:
        """Decode and emit one already-authorised line (kept for tests)."""

        text = line.decode("utf-8", errors="replace").strip()
        if not text:
            return
        try:
            payload = json.loads(text)
            if not isinstance(payload, dict):
                raise ValueError("expected a JSON object")
        except Exception as exc:
            self.last_error = f"Bad gaze line: {exc}"
            return
        self._emit_payload(payload)

    def _emit_payload(self, payload: dict) -> None:
        try:
            x = float(payload["x"])
            y = float(payload["y"])
        except Exception as exc:
            self.last_error = f"Bad gaze line: {exc}"
            return
        self.last_payload = payload
        try:
            self.on_gaze(x, y, bool(payload.get("px", False)))
        except Exception as exc:
            self.last_error = str(exc)
