"""Shared, user-facing error types.

Adapters raise these instead of raw ImportError/FileNotFoundError so the GUI
can translate them into actionable messages ("install vosk", "connect a
webcam", ...).  Every message is written to be displayed directly to users.
"""

from __future__ import annotations


class AccessibilityError(Exception):
    """Base class for all errors that the dashboard knows how to display."""


class DependencyMissingError(AccessibilityError):
    """An optional third-party package or model file is unavailable."""

    def __init__(self, dependency: str, hint: str = "") -> None:
        self.dependency = dependency
        self.hint = hint
        message = f"Missing dependency: {dependency}"
        if hint:
            message += f". {hint}"
        super().__init__(message)


class DeviceUnavailableError(AccessibilityError):
    """A physical device (webcam, microphone, switch) could not be opened."""

    def __init__(self, device: str, hint: str = "") -> None:
        self.device = device
        self.hint = hint
        message = f"Device unavailable: {device}"
        if hint:
            message += f". {hint}"
        super().__init__(message)


class CalibrationError(AccessibilityError):
    """Raised when there is not enough gaze data to build a calibration map."""


class AccessibilityPermissionError(AccessibilityError):
    """OS accessibility / camera / microphone permission was denied."""

    def __init__(self, permission: str, hint: str = "") -> None:
        self.permission = permission
        message = f"Permission required: {permission}"
        if hint:
            message += f". {hint}"
        super().__init__(message)
