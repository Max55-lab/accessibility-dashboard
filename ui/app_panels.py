"""Panels for the two application-agnostic adapters.

Both panels subclass the generic ``ModulePanel`` so start/stop/status/enabled
behave exactly like every other module.  They only add controls that are
specific to *finding applications* and *driving the active window*.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .module_panel import ModulePanel


class AppBridgePanel(ModulePanel):
    """Inventory of every installed program with search, launch and focus."""

    def __init__(self, module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(module, parent)
        cfg = module.effective_settings()

        self.add_check("scan_on_start", "Scan installed apps at startup", bool(cfg["scan_on_start"]))
        self.add_check(
            "auto_focus_after_launch", "Focus window after launch", bool(cfg["auto_focus_after_launch"])
        )
        self.add_line("cache_path", "Inventory cache file", str(cfg.get("cache_path") or ""))

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter applications…")
        self.search.textChanged.connect(self._render)
        self.add_custom_row("Filter", self.search)

        self.app_list = QListWidget()
        self.app_list.setAccessibleName("Discovered applications")
        self.app_list.setMinimumHeight(220)
        self.app_list.itemDoubleClicked.connect(self._launch_selected)
        self.add_custom_row("Installed applications", self.app_list)

        row = QHBoxLayout()
        refresh = QPushButton("Rescan")
        refresh.clicked.connect(lambda: module.rescan())
        launch = QPushButton("Launch")
        launch.clicked.connect(self._launch_selected)
        focus = QPushButton("Focus")
        focus.clicked.connect(self._focus_selected)
        profile = QPushButton("Save profile for focused app")
        profile.setToolTip("Remember current module settings for this application")
        profile.clicked.connect(self._save_profile)
        for button in (refresh, launch, focus, profile):
            row.addWidget(button)
        holder = QWidget()
        holder.setLayout(row)
        self.add_custom_row("Actions", holder)

        self.count_label = QLabel("0 applications found — start the bridge to scan.")
        self.add_custom_row("Status", self.count_label)
        self.focus_label = QLabel("Focused application: none")
        self.add_custom_row("Focus", self.focus_label)
        self._apps: List[Dict[str, Any]] = []
        self._last_focused = ""

    # ------------------------------------------------------------------
    def set_inventory(self, payload: Dict[str, Any]) -> None:
        """Called from the GUI bridge when ``app.inventory`` arrives."""

        if not isinstance(payload, dict):
            return
        self._apps = list(payload.get("apps", []))
        self.count_label.setText(f"{len(self._apps)} applications found")
        self._render()

    def set_focused(self, payload: Dict[str, Any]) -> None:
        name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
        self._last_focused = str(name)
        self.focus_label.setText(f"Focused application: {self._last_focused or 'none'}")

    def _save_profile(self) -> None:
        if not self._last_focused:
            self.focus_label.setText("Focused application: none — open an app first")
            return
        self.module.bus.publish("context.save", {"app": self._last_focused})

    def _render(self) -> None:
        needle = (self.search.text() or "").casefold().strip()
        self.app_list.clear()
        for app in self._apps:
            name = str(app.get("name", ""))
            if needle and needle not in name.casefold():
                continue
            item = QListWidgetItem(f"{name}  —  {app.get('source', '')}")
            item.setData(256, name)  # Qt.UserRole
            item.setToolTip(str(app.get("command", "")))
            self.app_list.addItem(item)

    def _selected_name(self) -> str:
        item = self.app_list.currentItem()
        return str(item.data(256)) if item is not None else ""

    def _launch_selected(self) -> None:
        name = self._selected_name()
        if name:
            self.module.launch(name)

    def _focus_selected(self) -> None:
        name = self._selected_name()
        if name:
            self.module.focus(name)


class AppControlPanel(ModulePanel):
    """Live control tree of the active window with progressive disclosure."""

    def __init__(self, module: Any, parent: Optional[QWidget] = None) -> None:
        super().__init__(module, parent)
        cfg = module.effective_settings()

        self.add_spin("max_targets", "Visible controls (progressive disclosure)", 3, 40, int(cfg["max_targets"]))
        self.add_spin("search_limit", "Maximum controls to index", 20, 1000, int(cfg["search_limit"]))
        self.add_check(
            "auto_refresh_on_focus", "Refresh tree when another app is focused",
            bool(cfg["auto_refresh_on_focus"]),
        )
        self.add_check(
            "ocr_enabled", "Add local OCR text for windows with no usable UI tree",
            bool(cfg.get("ocr_enabled", False)),
        )
        self.add_line(
            "ocr_languages", "OCR languages (Tesseract codes)",
            str(cfg.get("ocr_languages", "bos+hrv+srp_latn+eng")),
        )
        self.add_spin(
            "ocr_min_confidence", "Minimum OCR confidence (%)", 0, 100,
            int(cfg.get("ocr_min_confidence", 30)),
        )
        ocr_hint = QLabel(
            "OCR needs the local Tesseract binary and pytesseract. The screenshot "
            "never leaves this computer; recognised words become clickable targets."
        )
        ocr_hint.setWordWrap(True)
        self.add_custom_row("OCR privacy", ocr_hint)
        hint = QLabel(
            "Safety options (confirmation, dry run, verification) are global — "
            "set them in Settings."
        )
        hint.setWordWrap(True)
        self.add_custom_row("Safety", hint)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a control by name…")
        self.search.textChanged.connect(self._render)
        self.add_custom_row("Filter controls", self.search)

        self.control_list = QListWidget()
        self.control_list.setAccessibleName("Window controls")
        self.control_list.setMinimumHeight(220)
        self.control_list.itemDoubleClicked.connect(self._invoke_selected)
        self.add_custom_row("Controls in active window", self.control_list)

        row = QHBoxLayout()
        refresh = QPushButton("Refresh tree")
        refresh.clicked.connect(lambda: module.refresh(background=True))
        read = QPushButton("Read screen")
        read.clicked.connect(lambda: module.read_screen())
        invoke = QPushButton("Invoke selected")
        invoke.clicked.connect(self._invoke_selected)
        undo = QPushButton("Undo")
        undo.clicked.connect(lambda: module.bus.publish("ui.undo", {}))
        redo = QPushButton("Redo")
        redo.clicked.connect(lambda: module.bus.publish("ui.redo", {}))
        more = QPushButton("Show more")
        more.clicked.connect(self._show_more)
        for button in (refresh, read, invoke, undo, redo, more):
            row.addWidget(button)
        holder = QWidget()
        holder.setLayout(row)
        self.add_custom_row("Actions", holder)

        self.tree_label = QLabel("Tree: not loaded")
        self.add_custom_row("Backend", self.tree_label)
        self.screen_label = QLabel("Screen: —")
        self.add_custom_row("Last reading", self.screen_label)
        self._controls: List[Dict[str, Any]] = []
        self._extra = 0

    # ------------------------------------------------------------------
    def set_tree(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            return
        self._controls = list(payload.get("elements", []))
        self.tree_label.setText(
            f"Backend: {payload.get('backend', '?')} — {payload.get('total', 0)} controls"
        )
        self._render()

    def set_screen(self, payload: Dict[str, Any]) -> None:
        text = payload.get("text", "") if isinstance(payload, dict) else str(payload or "")
        self.screen_label.setText(text)

    def _render(self) -> None:
        needle = (self.search.text() or "").casefold().strip()
        limit = int(self.module.effective_settings().get("max_targets", 8)) + self._extra
        self.control_list.clear()
        shown = 0
        for control in self._controls:
            label = str(control.get("label", ""))
            if needle and needle not in label.casefold():
                continue
            item = QListWidgetItem(f"{label}  [{control.get('role', '')}]")
            item.setData(256, label)
            item.setToolTip(str(control.get("rect", "")))
            self.control_list.addItem(item)
            shown += 1
            if shown >= limit:
                break

    def _show_more(self) -> None:
        self._extra += 8
        self._render()

    def _invoke_selected(self) -> None:
        item = self.control_list.currentItem()
        if item is not None:
            self.module.invoke_named(str(item.data(256)))
