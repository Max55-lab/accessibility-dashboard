"""Accessibility pass for the dashboard's own widgets.

The dashboard serves people who rely on screen readers and keyboards, so it
must obey the same rules it enforces on other applications.  Instead of adding
``setAccessibleName()`` calls to fifteen page classes, this module walks the
widget tree once after construction and derives names from the labels that are
already on screen.  It also wires ``QLabel.setBuddy()`` for every form row and
makes sure interactive widgets accept keyboard focus.

Nothing here depends on a module being enabled: the pass is pure Qt and works
in offscreen tests as well as in the running application.
"""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QAbstractItemView,
    QAbstractSlider,
    QComboBox,
    QFormLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

# Widgets whose purpose is conveyed by a value/text rather than a container.
# QAbstractSpinBox matters: without it a form label would be bound to the
# spin box's private QLineEdit child instead of to the visible control.
INTERACTIVE_TYPES = (
    QAbstractButton,
    QAbstractSpinBox,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QAbstractSlider,
    QAbstractItemView,
)


def _clean(text: str) -> str:
    return " ".join(str(text or "").split()).strip()


def _first_focusable(widget: QWidget) -> QWidget:
    """A form row may be a container (slider + readout); return its control."""

    if _is_interactive(widget) and widget.focusPolicy() != Qt.FocusPolicy.NoFocus:
        return widget
    for child in widget.findChildren(QWidget):
        if _is_interactive(child) and child.isEnabled():
            return child
    return widget


def _is_interactive(widget: QWidget) -> bool:
    return isinstance(widget, INTERACTIVE_TYPES)


def _derived_name(widget: QWidget) -> str:
    """Best-effort name for a widget that has no form label."""

    for value in (
        widget.toolTip(),
        widget.windowTitle(),
        widget.objectName().replace("_", " ").replace(":", " ").title(),
    ):
        name = _clean(value)
        if name and name.casefold() not in ("qt", "form", "frame"):
            return name
    if isinstance(widget, QAbstractButton):
        return _clean(widget.text())
    return ""


def apply_accessibility(root: QWidget, force: bool = False) -> int:
    """Name controls, bind form labels and enable keyboard focus.

    Returns the number of widgets that received an accessible name.  Calling
    it more than once is safe: existing names are never overwritten unless
    ``force`` is requested explicitly by a caller.
    """

    named = 0

    # Form rows carry the human-readable label in the layout itself.  Qt does
    # not make that label a buddy automatically, which is why a screen reader
    # would otherwise announce only an anonymous "spin box".
    for layout in root.findChildren(QLayout):
        if not isinstance(layout, QFormLayout):
            continue
        previous: Optional[QWidget] = None
        for index in range(layout.count()):
            item = layout.itemAt(index)
            field = item.widget() if item is not None else None
            if field is None:
                continue
            # QFormLayout also stores the generated label items; only the
            # FieldRole widgets are controls that need a name.
            position = layout.getWidgetPosition(field)
            if position is None or position[1] != QFormLayout.ItemRole.FieldRole:
                continue
            target = _first_focusable(field)
            label = layout.labelForField(field)
            text = _clean(label.text()) if isinstance(label, QLabel) else ""
            if text:
                if force or not target.accessibleName():
                    target.setAccessibleName(text)
                    named += 1
                if isinstance(label, QLabel) and label.buddy() is None:
                    label.setBuddy(target)
            # Explicit tab order inside the form: query → spin → slider → button
            # in visual row order instead of widget creation order.
            if previous is not None and target is not previous and target.focusPolicy() != Qt.FocusPolicy.NoFocus:
                previous.setTabOrder(previous, target)
            if target.focusPolicy() != Qt.FocusPolicy.NoFocus:
                previous = target

    for widget in [root] + root.findChildren(QWidget):
        if isinstance(widget, QLabel) or not _is_interactive(widget):
            continue
        if force or not widget.accessibleName():
            name = _derived_name(widget)
            if name:
                widget.setAccessibleName(name)
                named += 1
        if widget.focusPolicy() == Qt.FocusPolicy.NoFocus:
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    return named


def focus_first_control(page: QWidget) -> bool:
    """Move keyboard focus into a newly shown page; return True on success.

    Hidden pages in a ``QStackedWidget`` are skipped; if none of the controls
    is visible yet (e.g. during construction or in an offscreen test) the first
    enabled control is still focused so keyboard navigation never dead-ends.
    """

    candidates = [
        widget
        for widget in [page] + page.findChildren(QWidget)
        if _is_interactive(widget)
        and widget.isEnabled()
        and widget.focusPolicy() != Qt.FocusPolicy.NoFocus
    ]
    for candidate in candidates:
        if candidate.isVisible():
            candidate.setFocus()
            return True
    if candidates:
        candidates[0].setFocus()
        return True
    return False


def focusable_widgets(page: QWidget) -> List[QWidget]:
    """Ordered list used by tests and by the switch scanner."""

    return [
        widget
        for widget in page.findChildren(QWidget)
        if _is_interactive(widget) and widget.isEnabled()
    ]
