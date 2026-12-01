"""Framework-agnostic core of the Accessibility Dashboard.

Nothing in this package imports PyQt6/PySide6 or any accessibility SDK at
import time.  Modules talk to the GUI through :mod:`core.event_bus`, which
keeps the adapters independently testable and swappable (the "Modular
Bridge" pattern).
"""
