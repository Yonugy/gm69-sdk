"""The application: owns the window, the scanner service and the two screens.

Only this thread touches tkinter. Scanner events arrive through
``service.events`` and are handled every 20 ms in _pump().
"""
from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path
from typing import Optional

from gm69 import ScannerSettings

from config import AppConfig
from reader_screen import ReaderScreen
from scanner_service import ScannerService
from settings_screen import SettingsScreen
from theme import DEFAULT_THEME, THEMES, Ui
from widgets import Toast

POLL_MS = 20


class KioskApp:
    def __init__(self, root: tk.Tk, service: ScannerService, config: AppConfig, config_path: Path):
        self.root = root
        self.service = service
        self.config = config
        self.config_path = config_path
        self.scanner_settings: ScannerSettings = config.scanner_settings()   # last known, until read
        self.root._dragged = False
        self.screen: Optional[tk.Frame] = None
        self.settings_open = False
        self._size = None
        self.rebuild()
        self.root.bind("<Configure>", self._on_resize)
        self.root.after(POLL_MS, self._pump)

    # ---------------------------------------------------------------- screens
    def rebuild(self, toast: str = "") -> None:
        """(Re)create the current screen, e.g. after the theme or window size changed."""
        page = self.screen.page_index if isinstance(self.screen, SettingsScreen) else 0
        if self.screen:
            self.screen.destroy()
        width = max(self.root.winfo_width(), 480)
        height = max(self.root.winfo_height(), 320)
        theme = THEMES.get(self.config.theme, THEMES[DEFAULT_THEME])
        self.ui = Ui(self.root, theme, width, height)
        self.root.configure(bg=theme.bg)
        self.toast = Toast(self.root, self.ui)
        if self.settings_open:
            self.screen = SettingsScreen(self.root, self.ui, self, page)
        else:
            self.screen = ReaderScreen(self.root, self.ui, self)
        self.screen.pack(fill="both", expand=True)
        self.screen.update_status()
        if toast:
            self.toast.show(toast)

    def open_settings(self) -> None:
        self.settings_open = True
        self.rebuild()
        self.screen.read_from_scanner()       # show the scanner's real settings

    def close_settings(self) -> None:
        self.settings_open = False
        self.rebuild()

    def _on_resize(self, event) -> None:
        if event.widget is not self.root:
            return
        size = (event.width, event.height)
        if self._size and size != self._size:
            if getattr(self, "_resize_job", None):
                self.root.after_cancel(self._resize_job)
            self._resize_job = self.root.after(300, self.rebuild)   # wait until resizing stops
        self._size = size

    # ---------------------------------------------------------------- scanner
    def recheck_scanner(self) -> None:
        self.toast.show("Checking the scanner…", seconds=1.5)
        self.service.recheck(lambda ok, error: self.toast.show(
            "Scanner is answering" if ok else "Scanner not responding", "ok" if ok else "error"))

    def update_scanner_settings(self, settings: ScannerSettings) -> None:
        for name, value in settings.known().items():
            setattr(self.scanner_settings, name, value)
        self.remember_scanner_settings()

    def remember_scanner_settings(self) -> None:
        self.config.remember_scanner(self.scanner_settings)
        self.save_config()

    def save_config(self) -> None:
        try:
            self.config.save(self.config_path)
        except OSError as e:
            self.toast.show(f"Couldn't save settings: {e}", "error", 4)

    def _pump(self) -> None:
        try:
            while True:
                event = self.service.events.get_nowait()
                kind = event[0]
                if kind == "scan":
                    if self.settings_open:            # test changes without leaving settings
                        self.toast.show(f"Scanned: {event[1].text}")
                    else:
                        self.screen.show_scan(event[1])
                elif kind == "status":
                    self.screen.update_status()
                elif kind == "done":
                    _, callback, result, error = event
                    callback(result, error)
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._pump)
