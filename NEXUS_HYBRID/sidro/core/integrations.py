"""Run an optional external tool and capture its output.

Detection of external tools lives in :mod:`sidro.core.tools_registry`.
"""

from __future__ import annotations

import subprocess


def run_command(cmd: list[str], timeout_s: int = 30) -> tuple[int, str]:
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s, shell=False)
        msg = (cp.stdout or "") + ("\n" + cp.stderr if cp.stderr else "")
        return cp.returncode, msg.strip()
    except Exception as exc:
        return 1, str(exc)
