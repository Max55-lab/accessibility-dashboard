from __future__ import annotations

import json
import socket
import time

from sidro.core.gaze import GazeServer, map_to_screen


def test_map_to_screen_clamps_and_scales():
    assert map_to_screen(0.0, 0.0, 1920, 1080) == (0, 0)
    assert map_to_screen(1.0, 1.0, 1920, 1080) == (1919, 1079)
    assert map_to_screen(-2.0, 3.0, 100, 50) == (0, 49)
    assert map_to_screen(0.5, 0.5, 1001, 1001) == (500, 500)


def test_server_receives_gaze_lines():
    received = []
    server = GazeServer(lambda x, y, px: received.append((x, y, px)), port=0)
    ok, msg = server.start()
    assert ok, msg
    try:
        with socket.create_connection(("127.0.0.1", server.port), timeout=5) as conn:
            conn.sendall(json.dumps({"x": 0.25, "y": 0.75}).encode() + b"\n")
            deadline = time.time() + 5
            while not received and time.time() < deadline:
                time.sleep(0.02)
        assert received == [(0.25, 0.75, False)]
    finally:
        server.stop()


def test_server_ignores_broken_lines():
    received = []
    server = GazeServer(lambda x, y, px: received.append((x, y)), port=0)
    ok, _ = server.start()
    assert ok
    try:
        with socket.create_connection(("127.0.0.1", server.port), timeout=5) as conn:
            conn.sendall(b"not json\n")
            conn.sendall(json.dumps({"x": 0.1, "y": 0.2, "px": True}).encode() + b"\n")
            deadline = time.time() + 5
            while not received and time.time() < deadline:
                time.sleep(0.02)
        assert received == [(0.1, 0.2)]
        assert "Bad gaze line" in server.last_error
    finally:
        server.stop()


def test_client_count_follows_the_connected_trackers():
    server = GazeServer(lambda x, y, px: None, port=0)
    ok, _ = server.start()
    assert ok
    try:
        conn = socket.create_connection(("127.0.0.1", server.port), timeout=5)
        deadline = time.time() + 5
        while server.clients == 0 and time.time() < deadline:
            time.sleep(0.02)
        assert server.clients == 1

        conn.close()
        deadline = time.time() + 5
        while server.clients and time.time() < deadline:
            time.sleep(0.02)
        assert server.clients == 0
    finally:
        server.stop()


def test_second_start_reports_already_running():
    server = GazeServer(lambda x, y, px: None, port=0)
    ok, _ = server.start()
    assert ok
    try:
        again, msg = server.start()
        assert again is True
        assert "already" in msg.lower()
    finally:
        server.stop()


def _wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_token_must_be_sent_before_coordinates():
    received = []
    server = GazeServer(lambda x, y, px: received.append((x, y)), port=0, token="a1b2c3d4")
    ok, msg = server.start()
    assert ok, msg
    try:
        with socket.create_connection(("127.0.0.1", server.port), timeout=5) as conn:
            conn.sendall(json.dumps({"token": "a1b2c3d4"}).encode() + b"\n")
            conn.sendall(json.dumps({"x": 0.5, "y": 0.5}).encode() + b"\n")
            assert _wait_for(lambda: bool(received))
        assert received == [(0.5, 0.5)]
    finally:
        server.stop()


def test_wrong_token_is_rejected_and_the_connection_closed():
    received = []
    server = GazeServer(lambda x, y, px: received.append((x, y)), port=0, token="a1b2c3d4")
    ok, _ = server.start()
    assert ok
    try:
        with socket.create_connection(("127.0.0.1", server.port), timeout=5) as conn:
            conn.sendall(json.dumps({"token": "nope"}).encode() + b"\n")
            conn.sendall(json.dumps({"x": 0.9, "y": 0.9}).encode() + b"\n")
            time.sleep(0.4)
        assert received == []
        assert "token" in server.last_error.lower()
    finally:
        server.stop()
