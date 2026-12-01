"""Runtime translations from the existing Qt Linguist ``.ts`` source.

Why not ``QTranslator``?
------------------------
``QTranslator`` needs a compiled ``.qm`` and widgets that call ``self.tr()``.
Neither is true here: this project ships ``i18n/dashboard_bs_BA.ts`` and its
labels are plain strings.  ``lrelease`` is not available on every machine, so
this small loader reads the XML directly and rewrites the text properties that
the dashboard actually uses.  It is deliberately dependency-free (stdlib +
PyQt6), offline and safe to call more than once.

Only languages with a source file are translated; English and unknown locales
leave the interface untouched.  A reverse map lets a live language change put
the original English strings back before applying a different language.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PyQt6.QtWidgets import (
    QComboBox,
    QLabel,
    QListWidget,
    QMenuBar,
    QTabWidget,
    QTableWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

_LOCALE_FILE = re.compile(r"^dashboard_([a-zA-Z]{2,3}_[a-zA-Z]{2,4})\.ts$")

# (getter, setter) pairs present on the widgets used by this dashboard.
_TEXT_PROPERTIES: Tuple[Tuple[str, str], ...] = (
    ("windowTitle", "setWindowTitle"),
    ("text", "setText"),
    ("title", "setTitle"),
    ("placeholderText", "setPlaceholderText"),
    ("toolTip", "setToolTip"),
    ("statusTip", "setStatusTip"),
    ("whatsThis", "setWhatsThis"),
)


class Localizer:
    """Loads one ``.ts`` file and applies it to a widget tree."""

    def __init__(self, language: str = "", directory: Optional[Path] = None) -> None:
        self.directory = Path(directory) if directory else Path(__file__).resolve().parents[1] / "i18n"
        self.language = ""
        self._messages: Dict[str, str] = {}
        self._reverse: Dict[str, str] = {}
        self.configure(language)

    @staticmethod
    def normalize(language: object) -> str:
        """Turn ``bs_BA`` / ``bs-BA`` into ``bs-BA``; English means 'no file'."""

        text = str(language or "").strip().replace("_", "-")
        if not text or text.casefold().startswith("en"):
            return ""
        return text

    @classmethod
    def available_languages(cls, directory: Optional[Path] = None) -> List[str]:
        """Locales for which a translation source file exists."""

        base = Path(directory) if directory else Path(__file__).resolve().parents[1] / "i18n"
        found = set()
        if not base.is_dir():
            return []
        for path in base.glob("dashboard_*.ts"):
            match = _LOCALE_FILE.match(path.name)
            if match:
                found.add(match.group(1).replace("_", "-"))
        return sorted(found)

    def configure(self, language: object) -> None:
        """Select a language and reload its messages (empty = no translation)."""

        self.language = self.normalize(language)
        self._messages = {}
        self._reverse = {}
        if not self.language:
            return
        path = self.directory / f"dashboard_{self.language.replace('-', '_')}.ts"
        if not path.is_file():
            return
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError):
            return
        for message in root.iter("message"):
            if message.get("type") == "unfinished":
                continue
            source = message.findtext("source") or ""
            translation = message.findtext("translation") or ""
            if source and translation:
                self._messages[source] = translation
                self._reverse.setdefault(translation, source)

    @property
    def active(self) -> bool:
        return bool(self._messages)

    def tr(self, text: object) -> str:
        value = str(text or "")
        return self._messages.get(value, value)

    def apply(self, root: QWidget) -> int:
        """Translate visible text in ``root`` and every child widget.

        Returns the number of changed strings.  Combo selection, tab selection
        and list selection are preserved; signals of edited combo boxes are
        blocked so translating cannot fire the user's change handlers.
        """

        return self._apply_messages(root, self._messages)

    def restore(self, root: QWidget) -> int:
        """Undo the previously applied language before switching to a new one."""

        return self._apply_messages(root, self._reverse)

    # ------------------------------------------------------------------
    # Internal mapping engine
    # ------------------------------------------------------------------
    def _apply_messages(self, root: QWidget, mapping: Dict[str, str]) -> int:
        if not mapping or root is None:
            return 0
        changed = 0
        widgets = [root] + root.findChildren(QWidget)
        for widget in widgets:
            if isinstance(widget, QComboBox):
                changed += self._translate_combo(widget, mapping)
            elif isinstance(widget, QTabWidget):
                changed += self._translate_tabs(widget, mapping)
            elif isinstance(widget, QListWidget):
                changed += self._translate_list(widget, mapping)
            elif isinstance(widget, QTableWidget):
                changed += self._translate_table_headers(widget)
            elif isinstance(widget, QTreeWidget):
                changed += self._translate_tree(widget, mapping)
            elif isinstance(widget, QMenuBar):
                changed += self._translate_menu_bar(widget, mapping)
            for getter, setter in _TEXT_PROPERTIES:
                read = getattr(widget, getter, None)
                write = getattr(widget, setter, None)
                if read is None or write is None:
                    continue
                try:
                    before = str(read())
                    after = mapping.get(before, before)
                    if after != before:
                        write(after)
                        changed += 1
                        self._refresh_accessible_name(widget, before, after)
                except (RuntimeError, TypeError):  # destroyed or read-only property
                    continue
        return changed

    @staticmethod
    def _refresh_accessible_name(widget: QWidget, before: str, after: str) -> None:
        """Keep screen-reader names in sync without erasing custom names."""

        # A QFormLayout label is the source of its field's accessible name.
        if isinstance(widget, QLabel):
            buddy = widget.buddy()
            if buddy is not None and buddy.accessibleName() == before:
                buddy.setAccessibleName(after)
        if widget.accessibleName() == before:
            widget.setAccessibleName(after)

    @staticmethod
    def _translate_combo(combo: QComboBox, mapping: Dict[str, str]) -> int:
        changed = 0
        index = combo.currentIndex()
        data = combo.currentData()
        combo.blockSignals(True)
        try:
            for row in range(combo.count()):
                before = combo.itemText(row)
                after = mapping.get(before, before)
                if after != before:
                    combo.setItemText(row, after)
                    changed += 1
            if index >= 0:
                restored = combo.findData(data) if data is not None else -1
                if restored < 0:
                    restored = min(index, max(combo.count() - 1, 0))
                combo.setCurrentIndex(restored)
        finally:
            combo.blockSignals(False)
        return changed

    @staticmethod
    def _translate_tabs(tabs: QTabWidget, mapping: Dict[str, str]) -> int:
        changed = 0
        current = tabs.currentIndex()
        for index in range(tabs.count()):
            before = tabs.tabText(index)
            after = mapping.get(before, before)
            if after != before:
                tabs.setTabText(index, after)
                changed += 1
            tip = tabs.tabToolTip(index)
            after_tip = mapping.get(tip, tip)
            if after_tip != tip:
                tabs.setTabToolTip(index, after_tip)
                changed += 1
        if current >= 0:
            tabs.setCurrentIndex(current)
        return changed

    @staticmethod
    def _translate_list(listing: QListWidget, mapping: Dict[str, str]) -> int:
        changed = 0
        for row in range(listing.count()):
            item = listing.item(row)
            if item is None:
                continue
            before = item.text()
            after = mapping.get(before, before)
            if after != before:
                item.setText(after)
                changed += 1
        return changed

    @staticmethod
    def _translate_table_headers(table: QTableWidget) -> int:
        return 0  # no table headers in the source translation yet

    @staticmethod
    def _translate_tree(tree: QTreeWidget, mapping: Dict[str, str]) -> int:
        changed = 0

        def walk(item: QTreeWidgetItem) -> None:
            nonlocal changed
            before = item.text(0)
            after = mapping.get(before, before)
            if after != before:
                item.setText(0, after)
                changed += 1
            for index in range(item.childCount()):
                walk(item.child(index))

        for row in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(row)
            if item is not None:
                walk(item)
        return changed

    @staticmethod
    def _translate_menu_bar(bar: QMenuBar, mapping: Dict[str, str]) -> int:
        changed = 0
        for action in bar.actions():
            before = action.text()
            after = mapping.get(before, before)
            if after != before:
                action.setText(after)
                changed += 1
        return changed
