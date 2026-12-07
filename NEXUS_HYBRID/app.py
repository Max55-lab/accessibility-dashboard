"""NEXUS HYBRID - one desktop app for using a computer with less effort.

Helpers: hover-to-click (with right click, double click, drag and scroll),
a big on-screen keyboard, single-switch scanning, a phrase board, voice
commands, an eye/head-tracker bridge, steerable read-aloud, screen OCR,
installed-app launching and window switching.

    python app.py                 start normally
    python app.py --safe-mode     factory settings, nothing started automatically
    python app.py --self-test     print what this computer is ready for, then exit
"""
from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QMessageBox

from nexus_hybrid.core.diagnostics import all_ok, format_report, run_checks
from nexus_hybrid.core.single_instance import acquire_instance_lock
from nexus_hybrid.ui.branding import app_icon
from nexus_hybrid.ui.main_window import MainWindow


def build_app(argv: Optional[Sequence[str]] = None) -> QApplication:
    # Keep Windows scaling exact on mixed-DPI laptops instead of rounding it.
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(list(argv if argv is not None else sys.argv))
    app.setApplicationName("NEXUS HYBRID")
    app.setOrganizationName("NEXUS")
    app.setWindowIcon(app_icon())
    return app


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="nexus-hybrid",
        description="NEXUS HYBRID - use this computer with less effort.",
    )
    parser.add_argument(
        "--safe-mode",
        action="store_true",
        help="start with factory settings: no saved settings and no global keys",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="print a diagnostics report and exit",
    )
    return parser.parse_args(list(argv) if argv is not None else sys.argv[1:])


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    app = build_app()
    if args.self_test:
        checks = run_checks()
        print(format_report(checks))
        return 0 if all_ok(checks) else 1

    lock = acquire_instance_lock()
    if lock is None:
        QMessageBox.information(
            None,
            "NEXUS HYBRID",
            "NEXUS HYBRID is already running.\n\nUse the window that is already open.",
        )
        return 0

    window = MainWindow(safe_mode=args.safe_mode)
    window.setWindowIcon(app_icon())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
