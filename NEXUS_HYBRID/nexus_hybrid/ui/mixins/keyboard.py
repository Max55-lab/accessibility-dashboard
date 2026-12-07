"""The floating big keyboard and navigation key bar."""

from __future__ import annotations

from nexus_hybrid.ui.key_bar import KeyBar
from nexus_hybrid.ui.keyboard_overlay import BigKeyboard


class KeyboardMixin:
    """The floating big keyboard and navigation key bar."""
    def open_keyboard(self) -> None:
        if self.keyboard is None:
            self.keyboard = BigKeyboard(self.key_size_slider.value())
        self.keyboard.dry_run = self.guard.dry_run
        self.keyboard.set_font_pt(self.key_size_slider.value())
        self.keyboard.show_without_focus()
        self.bus.publish("keyboard.opened", {})
        self._update_banner()

    def open_key_bar(self) -> None:
        if self.key_bar is None:
            self.key_bar = KeyBar(self.pointer, max(14, self.key_size_slider.value() // 2))
        self.key_bar.show_without_focus()
        self.bus.publish("keybar.opened", {})
        self._update_banner()
