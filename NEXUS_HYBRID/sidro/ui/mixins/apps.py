"""Installed apps, open windows, switching between them, and web addresses."""

from __future__ import annotations

import threading
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QListWidgetItem, QMessageBox

from sidro.core.apps import InstalledApp, discover_apps, launch_app
from sidro.core.web import address_url, open_url, search_url
from sidro.platforms.base import WindowRef


class AppsMixin:
    """Installed apps, open windows, switching, and the browser."""

    def refresh_apps(self) -> None:
        self.apps_status.setText("Looking for installed apps...")
        system = self._guided_system()

        def work() -> None:
            try:
                apps = discover_apps(system=system)
            except Exception:
                apps = []
            try:
                self.apps_loaded.emit(apps)
            except RuntimeError:
                pass  # the window was closed while the scan was still running

        threading.Thread(target=work, daemon=True).start()

    def _on_apps_loaded(self, apps: list) -> None:
        self.apps = list(apps)
        self.apps_list.clear()
        for app in self.apps:
            item = QListWidgetItem(app.name)
            item.setData(Qt.ItemDataRole.UserRole, app)
            item.setToolTip(app.target)
            self.apps_list.addItem(item)
        self.apps_status.setText(
            f"{len(self.apps)} apps found." if self.apps else "No apps found. Try Rescan."
        )
        self._filter_apps(self.apps_search.text())

    def _filter_apps(self, text: str) -> None:
        query = (text or "").lower().strip()
        for i in range(self.apps_list.count()):
            item = self.apps_list.item(i)
            item.setHidden(bool(query) and query not in item.text().lower())

    def _selected_app(self) -> Optional[InstalledApp]:
        item = self.apps_list.currentItem()
        if item is None:
            return None
        app = item.data(Qt.ItemDataRole.UserRole)
        return app if isinstance(app, InstalledApp) else None

    def open_selected_app(self) -> None:
        if self.guard.locked:
            QMessageBox.warning(
                self, "Panic lock", "The panic lock is on. Turn it off in Tutorial & help first."
            )
            return
        app = self._selected_app()
        if app is None:
            QMessageBox.information(self, "No app selected", "Pick an app from the list first.")
            return
        previous = self.adapter.front_window() if self.adapter is not None else None
        ok, msg = launch_app(app)
        self.apps_status.setText(msg)
        self.bus.publish("app.opened", {"name": app.name, "ok": ok})
        if ok:
            undo = (lambda: self._return_to_window(previous)) if previous is not None else None
            self.record_action("Open app", app.name, undo)

    def _return_to_window(self, window: Optional[WindowRef]) -> tuple[bool, str]:
        """Undo helper: bring the user back to the app they were in."""

        if window is None:
            return False, "There is no earlier window to return to."
        if self.adapter is None:
            return False, "Window switching is not available on this system."
        try:
            self.adapter.activate_window(window)
            return True, f"Returned to {window.title}."
        except Exception as exc:
            return False, f"Could not return to {window.title}: {exc}"

    def read_apps(self) -> None:
        if not self.apps:
            self._speak("I have not found any apps yet.")
            return
        names = ", ".join(a.name for a in self.apps[:30])
        self.read_view.setPlainText("\n".join(a.name for a in self.apps))
        self._speak(f"{len(self.apps)} apps. {names}")

    def refresh_windows(self) -> None:
        self.window_list.clear()
        self.windows = []
        if self.adapter is None:
            self.windows_status.setText("Window switching is not available on this system.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.windows = self.adapter.list_windows()
        except Exception as exc:
            self.windows = []
            self.windows_status.setText(f"Could not read open windows: {exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        for window in self.windows:
            item = QListWidgetItem(window.title)
            item.setData(Qt.ItemDataRole.UserRole, window)
            self.window_list.addItem(item)
        self.windows_status.setText(
            f"{len(self.windows)} open windows."
            if self.windows
            else "No open windows found (this needs the platform accessibility backend)."
        )

    def activate_selected_window(self) -> None:
        if self.guard.locked:
            QMessageBox.warning(
                self, "Panic lock", "The panic lock is on. Turn it off in Tutorial & help first."
            )
            return
        item = self.window_list.currentItem()
        if item is None or self.adapter is None:
            QMessageBox.information(self, "No window selected", "Refresh windows and pick one first.")
            return
        window = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(window, WindowRef):
            return
        previous = self.adapter.front_window() if self.adapter is not None else None
        try:
            self.adapter.activate_window(window)
            self.windows_status.setText(f"Switched to {window.title}")
            undo = (lambda: self._return_to_window(previous)) if previous is not None else None
            self.record_action("Switch window", window.title, undo)
        except Exception as exc:
            self.windows_status.setText(f"Could not switch: {exc}")
            QMessageBox.warning(self, "Could not switch window", str(exc))

    # ---------- web browsing ----------
    def _favourites(self) -> list:
        stored = self.store.data.get("favourites")
        if not isinstance(stored, list):
            return []
        return [site for site in stored if isinstance(site, dict) and site.get("url")]

    def _refresh_favourites(self) -> None:
        self.favourites_list.clear()
        for site in self._favourites():
            item = QListWidgetItem(site.get("name") or site["url"])
            item.setData(Qt.ItemDataRole.UserRole, site)
            item.setToolTip(site["url"])
            self.favourites_list.addItem(item)
        if self.favourites_list.count():
            self.favourites_list.setCurrentRow(0)  # so Open / Remove work straight away

    def _open_url(self, url: str) -> None:
        ok, msg = open_url(url)
        self.web_status.setText(msg)
        self.bus.publish("web.opened", {"url": url, "ok": ok})
        if ok:
            self._cue("choose")

    def open_address(self) -> None:
        text = self.address_edit.text().strip()
        url = address_url(text)
        if not url:
            if text:
                self.search_web()  # words, not an address
            else:
                self.web_status.setText("Type an address, or words to search for.")
            return
        self._open_url(url)

    def search_web(self) -> None:
        query = self.search_edit.text().strip() or self.address_edit.text().strip()
        url = search_url(query)
        if not url:
            self.web_status.setText("Type what you want to search for first.")
            return
        self._open_url(url)

    def open_favourite(self) -> None:
        item = self.favourites_list.currentItem()
        if item is None:
            self.web_status.setText("Pick a saved site first.")
            return
        self._open_url(str((item.data(Qt.ItemDataRole.UserRole) or {}).get("url", "")))

    def add_favourite(self) -> None:
        url = address_url(self.fav_url.text())
        if not url:
            self.web_status.setText("Type the site's address, for example example.com.")
            return
        name = self.fav_name.text().strip() or url
        favourites = self._favourites()
        favourites.append({"name": name, "url": url})
        self.store.data["favourites"] = favourites
        self.store.save()
        self.fav_name.clear()
        self.fav_url.clear()
        self._refresh_favourites()
        self.web_status.setText(f"Saved {name}.")
        self._announce(f"Saved {name}.")

    def remove_favourite(self) -> None:
        item = self.favourites_list.currentItem()
        if item is None:
            self.web_status.setText("Pick a saved site first.")
            return
        site = item.data(Qt.ItemDataRole.UserRole) or {}
        favourites = [f for f in self._favourites() if f.get("url") != site.get("url")]
        self.store.data["favourites"] = favourites
        self.store.save()
        self._refresh_favourites()
        self.web_status.setText(f"Removed {site.get('name', '')}.")
