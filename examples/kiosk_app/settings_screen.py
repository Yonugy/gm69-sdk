"""Settings screen: top bar, navigation rail on the left, and the pages from
settings_pages.py drawn on the right. Every change is sent straight away and
confirmed with a toast."""
from __future__ import annotations

import tkinter as tk

from gm69 import BaudRate, ScannerSettings

from config import AppConfig
from reader_screen import STATUS_TEXT, fit_text
from settings_pages import PAGES, Action, Choice, Info, Preview, Section, Switch
from theme import Ui, blend
from widgets import Button, ScrollPage, Segmented, StatusChip, Toggle, autowrap, confirm, on_tap

TWO_COLUMNS_FROM_DP = 560     # page width (in dp) from which sections sit side by side


class SettingsScreen(tk.Frame):
    def __init__(self, parent, ui: Ui, app, page_index: int = 0):
        t = ui.theme
        super().__init__(parent, bg=t.bg)
        self.ui, self.app = ui, app
        self.page_index = page_index
        self.sync_text = ""
        self.page_view: ScrollPage | None = None

        # --- top bar
        bar = tk.Frame(self, bg=t.bg)
        bar.pack(fill="x", padx=ui.dp(10), pady=ui.dp(8))
        Button(bar, ui, "‹", app.close_settings, height_dp=52, font_dp=24).pack(side="left")
        titles = tk.Frame(bar, bg=t.bg)
        titles.pack(side="left", padx=ui.dp(12))
        tk.Label(titles, text="Settings", bg=t.bg, fg=t.text, font=ui.font(20), anchor="w").pack(fill="x")
        tk.Label(titles, text="Scanner and display", bg=t.bg, fg=t.muted, font=ui.font(13), anchor="w").pack(fill="x")
        self.chip = StatusChip(bar, ui, app.recheck_scanner)
        self.chip.pack(side="right")

        # --- navigation rail + page area
        body = tk.Frame(self, bg=t.bg)
        body.pack(fill="both", expand=True)
        self.rail = tk.Frame(body, bg=t.rail, width=ui.dp(84))
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        self.content = tk.Frame(body, bg=t.rail)
        self.content.pack(side="left", fill="both", expand=True)
        self.content.bind("<Configure>", self._on_resize)
        self._last_columns = None

        self.update_status()
        self._build_rail()

    # ---------------------------------------------------------------- called by the app
    @property
    def scanner(self) -> ScannerSettings:
        return self.app.scanner_settings

    @property
    def config(self) -> AppConfig:
        return self.app.config

    def update_status(self) -> None:
        text, colour = STATUS_TEXT[self.app.service.status.state]
        self.chip.show("Connected" if text == "Scanner ready" else text, getattr(self.ui.theme, colour))
        if self.page_view is not None and PAGES[self.page_index].name == "System":
            self.refresh()

    def read_from_scanner(self) -> None:
        self.sync_text = "Reading settings…"

        def done(result, error):
            if error:
                self.sync_text = "Couldn't read the scanner's settings; showing saved values."
                self.app.toast.show("Couldn't read the scanner's settings. Showing the last saved values.", "warn", 4)
            else:
                self.sync_text = "Settings below were read from the scanner."
                self.app.update_scanner_settings(result)
                self.app.toast.show("Showing the scanner's current settings")
            self.refresh()

        self.app.service.read_settings(done)

    # ---------------------------------------------------------------- navigation
    def _build_rail(self) -> None:
        t, ui = self.ui.theme, self.ui
        for w in self.rail.winfo_children():
            w.destroy()
        for i, page in enumerate(PAGES):
            selected = i == self.page_index
            bg = blend(t.rail, t.text, 0.12) if selected else t.rail
            fg = t.accent if selected else t.muted
            item = tk.Frame(self.rail, bg=bg)          # items share the rail's height evenly
            item.pack(fill="both", expand=True, padx=ui.dp(6), pady=ui.dp(3))
            inner = tk.Frame(item, bg=bg)
            inner.place(relx=0.5, rely=0.5, anchor="center")
            tk.Label(inner, text=page.icon, bg=bg, fg=fg, font=ui.font(16)).pack()
            tk.Label(inner, text=page.name, bg=bg, fg=fg, font=ui.font(12)).pack()
            on_tap(item, lambda i=i: self.show_page(i))

    def show_page(self, index: int) -> None:
        self.page_index = index
        self._build_rail()
        self.refresh(keep_scroll=False)

    def _on_resize(self, event) -> None:
        columns = 2 if event.width / self.ui.scale >= TWO_COLUMNS_FROM_DP else 1
        if columns != self._last_columns:
            self._last_columns = columns
            self.refresh(keep_scroll=False)

    # ---------------------------------------------------------------- drawing a page
    def refresh(self, keep_scroll: bool = True) -> None:
        """Redraw the current page (cheap enough to do after every change)."""
        t, ui = self.ui.theme, self.ui
        scroll = self.page_view.canvas.yview()[0] if (keep_scroll and self.page_view) else 0.0
        if self.page_view:
            self.page_view.destroy()
        self.page_view = ScrollPage(self.content, bg=blend(t.bg, t.rail, 0.5))
        self.page_view.pack(fill="both", expand=True)

        sections = [s for s in PAGES[self.page_index].sections if not s.visible_if or s.visible_if(self)]
        columns = self._last_columns or 1
        cols = []
        for c in range(columns):
            col = tk.Frame(self.page_view.body, bg=self.page_view.body["bg"])
            col.grid(row=0, column=c, sticky="new", padx=ui.dp(8))
            self.page_view.body.grid_columnconfigure(c, weight=1, uniform="col")
            cols.append(col)
        for i, section in enumerate(sections):
            self._section(cols[i % columns], section)

        self.page_view.enable_scrolling()
        self.update_idletasks()
        self.page_view.canvas.yview_moveto(scroll)

    def _section(self, parent, section: Section) -> None:
        t, ui = self.ui.theme, self.ui
        tk.Label(parent, text=section.title.upper(), bg=parent["bg"], fg=t.accent, font=ui.font(13),
                 anchor="w").pack(fill="x", padx=ui.dp(4), pady=(ui.dp(14), ui.dp(6)))
        card = tk.Frame(parent, bg=t.surface, padx=ui.dp(14), pady=ui.dp(8))
        card.pack(fill="x")
        if section.note:
            self._wrapped(card, section.note, t.muted, 13).pack(fill="x", pady=(ui.dp(6), ui.dp(4)))
        for i, row in enumerate(section.rows):
            if i or section.note:
                tk.Frame(card, bg=t.divider, height=1).pack(fill="x", pady=ui.dp(4))
            draw = {Choice: self._choice, Switch: self._switch, Action: self._action,
                    Info: self._info, Preview: self._preview}[type(row)]
            draw(card, row)

    def _value(self, row):
        source = self.scanner if row.target == "scanner" else self.config
        return getattr(source, row.key)

    def _text(self, text) -> str:
        return text(self) if callable(text) else text

    def _wrapped(self, parent, text, colour, size_dp) -> tk.Label:
        label = tk.Label(parent, text=text, bg=parent["bg"], fg=colour, font=self.ui.font(size_dp),
                         justify="left", anchor="w")
        autowrap(label)
        return label

    def _titles(self, parent, title, subtitle, enabled=True) -> tk.Frame:
        t = self.ui.theme
        box = tk.Frame(parent, bg=parent["bg"])
        if title:
            tk.Label(box, text=title, bg=box["bg"], fg=t.text if enabled else t.muted,
                     font=self.ui.font(16), anchor="w").pack(fill="x")
        subtitle = self._text(subtitle)
        if subtitle:
            self._wrapped(box, subtitle, t.muted, 13).pack(fill="x")
        return box

    def _choice(self, card, row: Choice) -> None:
        ui = self.ui
        enabled = not row.enabled_if or row.enabled_if(self)
        self._titles(card, row.title, row.subtitle, enabled).pack(fill="x", pady=(ui.dp(6), ui.dp(6)))
        value = self._value(row)
        Segmented(card, ui, row.options, value, lambda v: self._changed(row, v), row.columns,
                  enabled).pack(fill="x", pady=(0, ui.dp(6)))
        if value in row.describe:
            self._wrapped(card, row.describe[value], ui.theme.muted, 13).pack(fill="x", pady=(0, ui.dp(6)))

    def _switch(self, card, row: Switch) -> None:
        ui = self.ui
        enabled = not row.enabled_if or row.enabled_if(self)
        line = tk.Frame(card, bg=card["bg"])
        line.pack(fill="x", pady=ui.dp(6))
        value = self._value(row)
        Toggle(line, ui, value, lambda v: self._changed(row, v), enabled).pack(side="right", padx=(ui.dp(12), 0))
        self._titles(line, row.title, row.subtitle, enabled).pack(side="left", fill="x", expand=True)
        if enabled:                                  # the whole row is a big tap target
            on_tap(line, lambda: self._changed(row, not value))

    def _action(self, card, row: Action) -> None:
        ui = self.ui
        line = tk.Frame(card, bg=card["bg"])
        line.pack(fill="x", pady=ui.dp(6))
        Button(line, ui, row.button, getattr(self, row.handler),
               kind="danger" if row.danger else "normal").pack(side="right", padx=(ui.dp(12), 0))
        self._titles(line, row.title, row.subtitle).pack(side="left", fill="x", expand=True)

    def _info(self, card, row: Info) -> None:
        self._titles(card, row.title, row.text).pack(fill="x", pady=self.ui.dp(6))

    def _preview(self, card, row: Preview) -> None:
        """A small kiosk card using the current theme and text size."""
        t, ui = self.ui.theme, self.ui
        border = tk.Frame(card, bg=t.accent, padx=ui.dp(2), pady=ui.dp(2))
        border.pack(pady=ui.dp(8))
        inner = tk.Frame(border, bg=t.surface, padx=ui.dp(20), pady=ui.dp(10))
        inner.pack()
        tk.Label(inner, text="SCANNED CODE", bg=t.surface, fg=t.good, font=ui.font(11)).pack()
        size = self.config.text_size or 40
        text, font = fit_text(ui, "4006381333931", ui.dp(size) // 2, ui.dp(260), ui.dp(60))
        tk.Label(inner, text=text, bg=t.surface, fg=t.text, font=font).pack()

    # ---------------------------------------------------------------- changes
    def _changed(self, row, value) -> None:
        if row.key == "baud_rate":
            self._confirm_baud(value)
        elif row.target == "app":
            self._change_app_setting(row, value)
        else:
            self._change_scanner_setting(row, value)

    def _label_for(self, row, value) -> str:
        if isinstance(row, Switch):
            return "on" if value else "off"
        return next((label for label, v in row.options if v == value), str(value))

    def _change_scanner_setting(self, row, value) -> None:
        name = row.title or next(s.title for p in PAGES for s in p.sections if row in s.rows)
        old = self._value(row)
        setattr(self.scanner, row.key, value)        # show the change at once
        self.refresh()
        message = f"{name}: {self._label_for(row, value)}"

        def done(confirmed, error):
            if error:
                setattr(self.scanner, row.key, old)
                self.app.toast.show(f"Couldn't change {name.lower()}: {error}", "error", 4)
                self.refresh()
            else:
                self.app.remember_scanner_settings()
                self.app.toast.show(message if confirmed else f"{message} (sent, not confirmed)",
                                    "ok" if confirmed else "warn")

        self.app.service.apply(row.key, value, done)

    def _change_app_setting(self, row, value) -> None:
        setattr(self.config, row.key, value)
        self.app.save_config()
        name = row.title or "Theme"
        if row.key == "theme":
            self.app.rebuild(toast=f"{name}: {value}")   # every colour changes: redraw everything
        else:
            self.refresh()
            self.app.toast.show(f"{name}: {self._label_for(row, value)}")

    def _confirm_baud(self, baud: BaudRate) -> None:
        def go():
            def done(confirmed, error):
                if error:
                    self.app.toast.show(f"Couldn't change baud rate: {error}", "error", 4)
                    return
                self.scanner.baud_rate = baud
                self.config.baudrate = baud.value
                self.app.service.baudrate = baud.value
                self.app.save_config()
                self.app.remember_scanner_settings()
                self.app.toast.show(f"Baud rate: {baud.value}")
                self.refresh()
            self.app.service.submit(lambda s: s.set_baud_rate(baud), done)

        confirm(self.app.root, self.ui, f"Switch to {baud.value} baud?",
                f"The scanner and this kiosk will both switch to {baud.value} baud. If the scanner can't use "
                "this speed, the connection will be lost until you switch back.", "Switch", go)

    # ---------------------------------------------------------------- action buttons (see settings_pages.py)
    def factory_reset(self) -> None:
        def go():
            def done(confirmed, error):
                if error:
                    self.app.toast.show(f"Factory reset failed: {error}", "error", 4)
                    return
                self.app.toast.show("Scanner reset to factory settings")
                self.app.service.baudrate = self.config.baudrate = 9600
                self.app.save_config()
                self.read_from_scanner()
            self.app.service.submit(lambda s: s.factory_reset(), done)

        confirm(self.app.root, self.ui, "Factory reset?",
                "All scanner settings go back to factory values (continuous mode, 9600 baud). "
                "Display settings are not changed.", "Reset", go, danger=True)

    def restore_display(self) -> None:
        def go():
            defaults = AppConfig()
            for f in ("theme", "text_size", "hold_seconds"):
                setattr(self.config, f, getattr(defaults, f))
            self.app.save_config()
            self.app.rebuild(toast="Display settings restored")

        confirm(self.app.root, self.ui, "Restore display?",
                "Theme, text size and hold time go back to their defaults.", "Restore", go)
