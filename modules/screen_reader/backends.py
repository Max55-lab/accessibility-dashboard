"""Native accessibility backends with a single common interface.

``AccessibilityBackend`` is deliberately tiny::

    describe_focused() -> dict | None
    describe_hovered() -> dict | None
    elements()         -> list[dict]
    activate(element)  -> None
    highlight(element) -> None

Windows uses UI Automation (the API NVDA builds on), Linux uses AT-SPI (Orca),
and macOS uses the Accessibility API (AXUIElement).  All SDK imports are lazy
and optional: a missing package produces an actionable error rather than an
import-time crash.
"""

from __future__ import annotations

import platform
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.errors import AccessibilityError, DependencyMissingError


@dataclass
class AccessibilityElement:
    """Backend-neutral description of one focusable UI element."""

    name: str
    role: str = ""
    value: str = ""
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    handle: Any = None
    backend: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "value": self.value,
            "rect": list(self.rect),
            "backend": self.backend,
        }

    @property
    def label(self) -> str:
        return self.name or self.value or self.role or "(unnamed)"


class AccessibilityBackend:
    """Interface implemented by every platform backend."""

    name = "base"

    def availability(self) -> tuple[bool, str]:
        """Capability probe: ``(ok, actionable_message)``; never raises.

        Distinguishes "module discovered" from "feature actually works" so the
        UI can show *ready* vs *setup required* / *permission required*.
        """

        return False, "Capability probing is not implemented for this backend."

    def describe_focused(self) -> Optional[AccessibilityElement]:
        raise NotImplementedError

    def describe_hovered(self) -> Optional[AccessibilityElement]:
        raise NotImplementedError

    def elements(self) -> List[AccessibilityElement]:
        raise NotImplementedError

    def activate(self, element: AccessibilityElement) -> None:
        raise NotImplementedError

    def highlight(self, element: AccessibilityElement) -> None:
        raise NotImplementedError


# ----------------------------------------------------------------------
# Qt fallback -- always available because the dashboard itself uses Qt
# ----------------------------------------------------------------------
class QtFallbackBackend(AccessibilityBackend):
    """Uses Qt's focus/widget introspection when no native tree is available.

    This is also what makes ``read hovered text`` work inside the dashboard:
    ``QApplication.widgetAt(cursor)`` finds the widget under the pointer and
    its accessible name / text / tooltip is read aloud.
    """

    name = "qt"

    def __init__(self) -> None:
        self._original_styles: Dict[int, tuple[Any, str]] = {}

    def availability(self) -> tuple[bool, str]:
        try:
            from PyQt6.QtWidgets import QApplication

            if QApplication.instance() is not None:
                return True, "Qt fallback available."
        except Exception as exc:
            return False, f"Qt not ready: {exc}"
        return False, "Qt application is not running yet."

    def _app(self) -> Any:
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is None:
            raise AccessibilityError("Qt application is not running.")
        return app

    @staticmethod
    def _describe(widget: Any, backend_name: str = "qt") -> Optional[AccessibilityElement]:
        if widget is None:
            return None
        name = (
            getattr(widget, "accessibleName", lambda: "")()
            or getattr(widget, "windowTitle", lambda: "")()
            or getattr(widget, "text", lambda: "")()
            or widget.__class__.__name__
        )
        value = ""
        if hasattr(widget, "toPlainText"):
            value = widget.toPlainText()[:200]
        elif hasattr(widget, "text") and callable(widget.text):
            candidate = widget.text()
            value = candidate[:200] if isinstance(candidate, str) else ""
        tip = getattr(widget, "toolTip", lambda: "")()
        if tip and tip not in name:
            value = (value + " " + tip).strip()
        geometry = widget.geometry()
        try:
            from PyQt6.QtCore import QPoint

            origin = widget.mapToGlobal(QPoint(0, 0))
            left, top = origin.x(), origin.y()
        except Exception:  # pragma: no cover
            left, top = geometry.x(), geometry.y()
        return AccessibilityElement(
            name=str(name),
            role=widget.metaObject().className(),
            value=value,
            rect=(left, top, geometry.width(), geometry.height()),
            handle=widget,
            backend=backend_name,
        )

    def describe_focused(self) -> Optional[AccessibilityElement]:
        app = self._app()
        widget = app.focusWidget() or app.activeWindow()
        return self._describe(widget)

    def describe_hovered(self) -> Optional[AccessibilityElement]:
        from PyQt6.QtGui import QCursor

        app = self._app()
        widget = app.widgetAt(QCursor.pos())
        # Prefer the innermost child that carries an accessible name.
        if widget is not None:
            for child in widget.children():
                if hasattr(child, "accessibleName") and child.accessibleName():
                    widget = child
                    break
        return self._describe(widget)

    def elements(self) -> List[AccessibilityElement]:
        app = self._app()
        result: List[AccessibilityElement] = []
        for window in app.topLevelWidgets():
            if not window.isVisible():
                continue
            for widget in window.findChildren(type(window)) + window.findChildren(object):
                if not widget.isVisible() or not widget.isEnabled():
                    continue
                if not hasattr(widget, "accessibleName"):
                    continue
                element = self._describe(widget)
                if element and element.label:
                    result.append(element)
        # Deduplicate by widget identity while preserving order.
        seen: set[int] = set()
        unique: List[AccessibilityElement] = []
        for element in result:
            key = id(element.handle)
            if key not in seen:
                seen.add(key)
                unique.append(element)
        return unique[:200]

    def activate(self, element: AccessibilityElement) -> None:
        widget = element.handle
        if widget is None:
            return
        try:
            from PyQt6.QtCore import QMetaObject, Qt

            if hasattr(widget, "click"):
                QMetaObject.invokeMethod(widget, "click", Qt.ConnectionType.QueuedConnection)
            else:
                widget.setFocus()
        except Exception:  # pragma: no cover
            pass

    def highlight(self, element: AccessibilityElement) -> None:
        widget = element.handle
        if widget is None:
            return
        try:
            key = id(widget)
            if key not in self._original_styles:
                self._original_styles[key] = (widget, widget.styleSheet())
            widget.setStyleSheet(
                self._original_styles[key][1]
                + "QWidget { border: 3px solid #ffcc66; }"
            )
        except Exception:  # pragma: no cover
            pass

    def clear_highlight(self) -> None:
        """Restore the exact stylesheet that was present before highlighting."""

        for key, (widget, style) in list(self._original_styles.items()):
            try:
                widget.setStyleSheet(style)
            except RuntimeError:  # C++ object was destroyed in the meantime
                pass
            finally:
                self._original_styles.pop(key, None)


# ----------------------------------------------------------------------
# Windows UI Automation (NVDA concept)
# ----------------------------------------------------------------------
class WindowsUIABackend(AccessibilityBackend):
    """Reads the Windows accessibility tree via UIAutomation COM.

    Mirrors the approach NVDA uses: obtain ``IUIAutomation``, ask for the
    focused element, then read ``Current.Name`` / ``Current.ControlType``.
    Requires ``pip install comtypes`` (optional dependency).
    """

    name = "uia"

    def availability(self) -> tuple[bool, str]:
        if self._uia is None:
            return False, "Windows UI Automation is not initialized."
        return True, "Windows UI Automation ready."

    def __init__(self) -> None:
        self._uia: Any = None
        self._client: Any = None
        self._elements_cache: tuple[float, List[AccessibilityElement]] = (0.0, [])
        self._initialize()

    def _initialize(self) -> None:
        if platform.system() != "Windows":
            raise AccessibilityError("UIA backend is only available on Windows.")
        try:
            import comtypes
            import comtypes.client
        except ImportError as exc:
            raise DependencyMissingError(
                "comtypes", "Install it with 'pip install comtypes' to use native UIA."
            ) from exc
        try:
            self._client = comtypes.client.GetModule("UIAutomationClient")
            self._uia = comtypes.CoCreateInstance(
                self._client.CLSID_CUIAutomation,
                interface=self._client.IUIAutomation,
            )
        except Exception as exc:
            raise DependencyMissingError(
                "Windows UI Automation",
                f"The native UIA type library could not be loaded ({exc}). "
                "Check that Windows accessibility support is enabled; the Qt fallback will be used.",
            ) from exc

    def _wrap(self, element: Any) -> Optional[AccessibilityElement]:
        if element is None:
            return None
        try:
            current = element.Current
            rect = current.BoundingRectangle
            return AccessibilityElement(
                name=str(current.Name or ""),
                role=str(getattr(current.ControlType, "ProgrammaticName", "")),
                value=str(current.HelpText or ""),
                rect=(int(rect.left), int(rect.top), int(rect.width), int(rect.height)),
                handle=element,
                backend=self.name,
            )
        except Exception:
            return None

    def describe_focused(self) -> Optional[AccessibilityElement]:
        return self._wrap(self._uia.GetFocusedElement())

    def describe_hovered(self) -> Optional[AccessibilityElement]:
        try:
            import ctypes
            from ctypes import wintypes

            point = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
            element = self._uia.ElementFromPoint(point)
            return self._wrap(element)
        except Exception:
            return self.describe_focused()

    def _container_window(self, element: Any) -> Any:
        """Climb to the nearest window; searching the whole desktop is too slow."""

        try:
            walker = self._uia.RawViewWalker
            current = element
            for _ in range(12):
                parent = walker.GetParent(current)
                if parent is None:
                    break
                current = parent
                if getattr(parent.Current.ControlType, "ProgrammaticName", "") == "ControlType.Window":
                    return parent
        except Exception:
            pass
        return element

    def elements(self) -> List[AccessibilityElement]:
        now = time.monotonic()
        if self._elements_cache and now - self._elements_cache[0] < 0.5:
            return list(self._elements_cache[1])
        try:
            focused = self._uia.GetFocusedElement()
            scope = self._container_window(focused) if focused is not None else self._uia.GetRootElement()
            condition = self._uia.CreateTrueCondition()
            children = scope.FindAll(self._client.TreeScope_Descendants, condition)
            result = [self._wrap(children.GetElement(i)) for i in range(min(children.Length, 200))]
            values = [e for e in result if e]
            self._elements_cache = (now, values)
            return list(values)
        except Exception:
            return []

    def activate(self, element: AccessibilityElement) -> None:
        try:
            pattern = element.handle.GetCurrentPattern(self._client.InvokePattern_PatternId)
            pattern.Invoke()
        except Exception:
            try:
                element.handle.SetFocus()
            except Exception:
                pass

    def highlight(self, element: AccessibilityElement) -> None:
        # NVDA draws a focus rectangle; here we only expose the bounding box
        # so the GUI can draw its own overlay (see ui/main_window.py).
        return None


# ----------------------------------------------------------------------
# Linux AT-SPI (Orca concept)
# ----------------------------------------------------------------------
class LinuxATSPIBackend(AccessibilityBackend):
    """Traverses the AT-SPI desktop used by Orca."""

    name = "atspi"

    def availability(self) -> tuple[bool, str]:
        try:
            desktop = self._atspi.Registry.getDesktop(0)
            apps = [a for a in desktop]
            return True, f"AT-SPI ready ({len(apps)} apps)."
        except Exception as exc:
            return (
                False,
                f"AT-SPI registry unreachable ({exc}). Enable accessibility / "
                "install python3-pyatspi.",
            )

    def __init__(self) -> None:
        try:
            import pyatspi  # type: ignore

            self._atspi = pyatspi
        except Exception as exc:
            raise DependencyMissingError(
                "pyatspi", "Install AT-SPI support (e.g. 'python3-pyatspi') and enable accessibility."
            ) from exc

    @staticmethod
    def _wrap(obj: Any, backend_name: str) -> AccessibilityElement:
        try:
            name = obj.name or ""
            role = obj.getRoleName() or ""
            extents = obj.queryComponent().getExtents(0)
            rect = (extents.x, extents.y, extents.width, extents.height)
        except Exception:
            name, role, rect = (str(getattr(obj, "name", "") or ""), "", (0, 0, 0, 0))
        return AccessibilityElement(name, role, "", rect, obj, backend_name)

    # Safe action names that count as "activation"; never guess action 0.
    _SAFE_ACTIONS = ("click", "press", "activate", "jump", "open")

    @staticmethod
    def _children(obj: Any) -> List[Any]:
        """Children of an AT-SPI node, robust to partially-broken providers."""

        try:
            count = int(getattr(obj, "childCount", 0) or 0)
        except Exception:
            count = 0
        out: List[Any] = []
        if count and hasattr(obj, "getChildAtIndex"):
            for i in range(max(0, count)):
                try:
                    child = obj.getChildAtIndex(i)
                except Exception:
                    continue
                if child is not None:
                    out.append(child)
        if not out:
            try:
                out = [c for c in obj if c is not None]
            except Exception:
                out = []
        return out

    def _walk(
        self,
        obj: Any,
        depth: int = 0,
        _seen: Optional[set] = None,
        _max_depth: int = 18,
        _max_total: int = 500,
    ) -> List[Any]:
        """Robust depth-first walk; bounded depth + total, cycle-safe."""

        if obj is None:
            return []
        seen = _seen if _seen is not None else set()
        if id(obj) in seen:
            return []
        seen.add(id(obj))
        found: List[Any] = [obj]
        if depth >= _max_depth or len(found) >= _max_total:
            return found
        for child in self._children(obj):
            if len(found) >= _max_total:
                break
            found.extend(self._walk(child, depth + 1, seen, _max_depth, _max_total - len(found)))
        return found

    def describe_focused(self) -> Optional[AccessibilityElement]:
        try:
            desktop = self._atspi.Registry.getDesktop(0)
            for app in desktop:
                for obj in self._walk(app):
                    try:
                        if self._atspi.STATE_FOCUSED in obj.getState().getStates():
                            return self._wrap(obj, self.name)
                    except Exception:
                        continue
        except Exception:
            pass
        return None

    def describe_hovered(self) -> Optional[AccessibilityElement]:
        # AT-SPI has no universal hover event; fall back to focus.
        return self.describe_focused()

    def elements(self) -> List[AccessibilityElement]:
        """Walk the *active* window first; fall back to all apps."""

        try:
            desktop = self._atspi.Registry.getDesktop(0)
            objects: List[Any] = []
            active = self._active_window(desktop)
            if active is not None:
                objects.extend(self._walk(active))
            else:
                for app in desktop:
                    objects.extend(self._walk(app))
            return [self._wrap(o, self.name) for o in objects[:200]]
        except Exception:
            return []

    def _active_window(self, desktop: Any) -> Any:
        """The top-level window with STATE_ACTIVE, if any."""

        try:
            active_state = self._atspi.STATE_ACTIVE
        except Exception:
            active_state = None
        if active_state is None:
            return None
        for app in desktop:
            for child in self._children(app):
                try:
                    states = child.getState().getStates()
                except Exception:
                    continue
                if active_state in states:
                    return child
        return None

    def activate(self, element: AccessibilityElement) -> None:
        """Activate via a *safe named* AT-SPI action; never guess action 0.

        Raises ``AccessibilityError`` if no safe activation action exists, so
        the caller (``ActionExecutor``) reports failure instead of silently
        pressing an unknown action.
        """

        handle = getattr(element, "handle", None)
        if handle is None:
            raise AccessibilityError(f"No AT-SPI handle for '{element.label}'.")
        try:
            action = handle.queryAction()
            names = [str(action.getName(i) or "").lower() for i in range(int(action.nActions))]
        except Exception as exc:
            raise AccessibilityError(f"No activation action for '{element.label}'.") from exc
        for preferred in self._SAFE_ACTIONS:
            if preferred in names:
                action.doAction(names.index(preferred))
                return
        raise AccessibilityError(
            f"'{element.label}' exposes no safe activation action "
            f"(has {names or 'none'}); not guessing."
        )

    def highlight(self, element: AccessibilityElement) -> None:
        return None


# ----------------------------------------------------------------------
# macOS Accessibility (AXUIElement)
# ----------------------------------------------------------------------
class MacAXBackend(AccessibilityBackend):
    """Uses the system-wide AXUIElement API (requires pyobjc + TCC permission)."""

    name = "ax"

    def availability(self) -> tuple[bool, str]:
        try:
            from ApplicationServices import AXIsProcessTrusted  # type: ignore

            if not AXIsProcessTrusted():
                return (
                    False,
                    "Grant Accessibility permission: System Settings > "
                    "Privacy & Security > Accessibility.",
                )
            return True, "macOS Accessibility (AX) ready."
        except Exception as exc:
            return False, f"AX unavailable: {exc}"

    def __init__(self) -> None:
        try:
            from ApplicationServices import (  # type: ignore
                AXUIElementCopyAttributeValue,
                AXUIElementCreateSystemWide,
                kAXChildrenAttribute,
                kAXFocusedApplicationAttribute,
                kAXFocusedUIElementAttribute,
                kAXRoleAttribute,
                kAXTitleAttribute,
                kAXValueAttribute,
            )

            self._ax = AXUIElementCopyAttributeValue
            self._system = AXUIElementCreateSystemWide()
            self._attrs = {
                "focused": kAXFocusedUIElementAttribute,
                "focused_app": kAXFocusedApplicationAttribute,
                "children": kAXChildrenAttribute,
                "role": kAXRoleAttribute,
                "title": kAXTitleAttribute,
                "value": kAXValueAttribute,
            }
        except Exception as exc:
            raise DependencyMissingError(
                "pyobjc-framework-ApplicationServices",
                f"Required for macOS accessibility ({exc}). Also grant Accessibility permission.",
            ) from exc

    def _attr(self, element: Any, key: str) -> Any:
        try:
            error, value = self._ax(element, self._attrs[key], None)
            return value if error == 0 else None
        except Exception:
            return None

    def _wrap(self, element: Any) -> Optional[AccessibilityElement]:
        if element is None:
            return None
        return AccessibilityElement(
            name=str(self._attr(element, "title") or ""),
            role=str(self._attr(element, "role") or ""),
            value=str(self._attr(element, "value") or ""),
            handle=element,
            backend=self.name,
        )

    def describe_focused(self) -> Optional[AccessibilityElement]:
        return self._wrap(self._attr(self._system, "focused"))

    def _collect(self, root: Any, limit: int = 200) -> List[Any]:
        """Breadth-first walk of the focused app; GUI tests use a fake AX tree."""

        queue = [root]
        seen: set[int] = set()
        result: List[Any] = []
        while queue and len(result) < limit:
            current = queue.pop(0)
            if current is None or id(current) in seen:
                continue
            seen.add(id(current))
            result.append(current)
            children = self._attr(current, "children") or []
            if isinstance(children, (list, tuple)):
                queue.extend(children)
        return result

    def describe_hovered(self) -> Optional[AccessibilityElement]:
        try:
            from ApplicationServices import AXUIElementCopyElementAtPosition  # type: ignore
            from AppKit import NSEvent  # type: ignore

            point = NSEvent.mouseLocation()
            error, element = AXUIElementCopyElementAtPosition(
                self._system, float(point.x), float(point.y)
            )
            if error == 0 and element is not None:
                return self._wrap(element)
        except Exception:
            pass
        return self.describe_focused()

    def elements(self) -> List[AccessibilityElement]:
        root = self._attr(self._system, "focused_app") or self._attr(self._system, "focused")
        if root is None:
            return []
        wrapped = [self._wrap(element) for element in self._collect(root)]
        return [element for element in wrapped if element]

    def activate(self, element: AccessibilityElement) -> None:
        try:
            from ApplicationServices import AXUIElementPerformAction, kAXPressAction  # type: ignore

            AXUIElementPerformAction(element.handle, kAXPressAction)
        except Exception:
            pass

    def highlight(self, element: AccessibilityElement) -> None:
        return None


# ----------------------------------------------------------------------
# Semantic reading helpers (UC-05) -- independent of the native backend.
# ----------------------------------------------------------------------
HEADING_ROLES: tuple[str, ...] = ("heading", "heading1", "heading2", "heading3", "naglasak", "naslov")
TABLE_ROLES: tuple[str, ...] = ("table", "grid", "dataitem", "cell", "row", "columnheader", "rowheader")


def _role(element: AccessibilityElement) -> str:
    return str(getattr(element, "role", "") or "").casefold()


def read_headings(elements: list[AccessibilityElement]) -> list[str]:
    """Return heading texts in tree order for a "read headings" command."""

    result: list[str] = []
    for element in elements:
        role = _role(element)
        if any(token in role for token in HEADING_ROLES) and element.label:
            result.append(element.label)
    return result


def read_table(elements: list[AccessibilityElement], name: str = "") -> list[str]:
    """Group table cells into rows using the accessible tree and geometry.

    Native trees expose cells as DataItem/Cell roles with a bounding rectangle.
    Grouping by the top coordinate is a pragmatic, application-agnostic way to
    reconstruct rows without baking in any vendor-specific API.
    """

    needle = str(name or "").casefold().strip()
    cells = [
        element
        for element in elements
        if any(token in _role(element) for token in TABLE_ROLES)
        and (not needle or needle in element.label.casefold() or needle in _role(element))
    ]
    rows: dict[int, list[tuple[int, str]]] = {}
    for element in cells:
        top = int(getattr(element, "rect", (0, 0, 0, 0))[1] or 0)
        left = int(getattr(element, "rect", (0, 0, 0, 0))[0] or 0)
        rows.setdefault(top, []).append((left, element.label or element.value))
    lines: list[str] = []
    for top in sorted(rows):
        ordered = [text for _, text in sorted(rows[top])]
        if ordered:
            lines.append(f"Row {len(lines) + 1}: " + " | ".join(ordered))
    return lines


class BrailleOutput:
    """Sends short text to a local BRLTTY display, with a safe no-op fallback.

    BRLTTY exposes a ``brltty`` command-line tool and a screen reader bridge.
    We prefer its stdin mode; if the tool is missing, the text still goes to
    TTS and the status bar, so the feature degrades gracefully.
    """

    def __init__(self, bus: Any, enabled: bool = False) -> None:
        self.bus = bus
        self.enabled = bool(enabled)

    def display(self, text: str) -> bool:
        text = " ".join(str(text or "").split())[:160]
        if not text or not self.enabled:
            return False
        import shutil
        import subprocess

        executable = shutil.which("brltty")
        if executable is None:
            self.bus.warning("Braille", "BRLTTY is not installed; showing text on screen instead.")
            self.bus.publish("braille.text", {"text": text, "sent": False})
            return False
        try:
            subprocess.run(
                [executable, "-w"],
                input=text.encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
            self.bus.publish("braille.text", {"text": text, "sent": True})
            return True
        except Exception as exc:
            self.bus.warning("Braille", f"BRLTTY output failed: {exc}")
            self.bus.publish("braille.text", {"text": text, "sent": False})
            return False


def create_backend(name: str = "auto") -> AccessibilityBackend:
    """Select a backend, falling back to Qt when the native one is unusable.

    With ``auto`` a missing optional package (or a broken OS type library, e.g.
    UIA failing to load on Windows) must not prevent the reader from starting.
    An explicitly requested backend still raises so the user sees the real
    reason in the error banner.
    """

    requested = (name or "auto").lower()
    if requested in ("qt", "fallback"):
        return QtFallbackBackend()
    if requested == "auto":
        system = platform.system()
        name = {"Windows": "uia", "Darwin": "ax", "Linux": "atspi"}.get(system, "qt")
    else:
        name = requested
    if name in ("qt", "fallback"):
        return QtFallbackBackend()
    try:
        if name == "uia":
            return WindowsUIABackend()
        if name == "atspi":
            return LinuxATSPIBackend()
        if name == "ax":
            return MacAXBackend()
    except AccessibilityError as exc:
        if requested == "auto":
            fallback = QtFallbackBackend()
            fallback.fallback_reason = str(exc)
            return fallback
        raise
    return QtFallbackBackend()
