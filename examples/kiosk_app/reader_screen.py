"""Landing screen: shows the last scanned code in a big card.

States of the card:
  idle      "READY" + hint (in Touch screen mode: "Tap here to scan")
  scanning  Touch screen mode, waiting for a code (tap again to stop)
  result    "SCANNED CODE" + the code, time read and a countdown bar
  offline   scanner disconnected or not answering
"""
from __future__ import annotations

import time
import tkinter as tk
from typing import Callable, Optional

from gm69 import ReadMode, ScanResult

from theme import Ui
from widgets import Button, StatusChip, on_tap

STATUS_TEXT = {
    "connecting": ("Connecting…", "warn"),
    "ready": ("Scanner ready", "good"),
    "no_response": ("No response", "bad"),
    "disconnected": ("Disconnected", "bad"),
}


class ReaderScreen(tk.Frame):
    def __init__(self, parent, ui: Ui, app):
        t = ui.theme
        super().__init__(parent, bg=t.bg)
        self.ui, self.app = ui, app
        self._result: Optional[ScanResult] = None
        self._shown_at = 0.0
        self._scanning_until = 0.0
        self._tick = None

        # --- top bar: Settings button, title, status chip
        bar = tk.Frame(self, bg=t.bg)
        bar.pack(fill="x", padx=ui.dp(12), pady=(ui.dp(10), ui.dp(6)))
        Button(bar, ui, "⚙  Settings", app.open_settings, height_dp=40, font_dp=13).pack(side="left")
        self.chip = StatusChip(bar, ui, app.recheck_scanner)     # packed before the title: on small
        self.chip.pack(side="right")                              # screens the title gives way, not the chip
        narrow = parent.winfo_width() / ui.scale < 600                # 3.5" screens: short title
        tk.Label(bar, text="YonuKiosk" if narrow else "YonuKiosk Barcode Scanner", bg=t.bg, fg=t.text,
                 font=ui.font(16),
                 anchor="w").pack(side="left", fill="x", expand=True, padx=ui.dp(12))

        # --- result card (the border is a frame around it, coloured by state)
        self.border = tk.Frame(self, bg=t.accent, padx=ui.dp(2), pady=ui.dp(2))
        self.border.pack(fill="both", expand=True, padx=ui.dp(12), pady=(0, ui.dp(12)))
        self.card = tk.Frame(self.border, bg=t.surface)
        self.card.pack(fill="both", expand=True)
        inner = tk.Frame(self.card, bg=t.surface)
        inner.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.92)
        self.caption = tk.Label(inner, bg=t.surface, font=ui.font(13))
        self.caption.pack()
        self.code = tk.Label(inner, bg=t.surface, fg=t.text, justify="center")
        self.code.pack(pady=ui.dp(4))
        self.detail = tk.Label(inner, bg=t.surface, fg=t.muted, font=ui.font(13))
        self.detail.pack()
        self.bar = tk.Canvas(self.card, height=ui.dp(4), bg=t.surface, highlightthickness=0)
        on_tap(self.card, self._card_tapped)
        for w in (inner, self.caption, self.code, self.detail):
            on_tap(w, self._card_tapped)
        self.card.bind("<Configure>", lambda e: self._render())

    # ---------------------------------------------------------------- called by the app
    def show_scan(self, result: ScanResult) -> None:
        self._result = result
        self._shown_at = time.monotonic()
        self._scanning_until = 0.0
        self._render()
        self._start_ticking()

    def update_status(self) -> None:
        text, colour = STATUS_TEXT[self.app.service.status.state]
        self.chip.show(text, getattr(self.ui.theme, colour))
        self._render()

    # ---------------------------------------------------------------- touch screen mode
    def _touch_mode(self) -> bool:
        return self.app.scanner_settings.read_mode is ReadMode.HOST

    def _card_tapped(self) -> None:
        if not self._touch_mode() or self.app.service.status.state != "ready":
            return
        if self._scanning_until:
            self._scanning_until = 0.0
            self.app.service.submit(lambda s: s.stop_decode())
        else:
            timeout = self.app.scanner_settings.scan_timeout or 0
            self._scanning_until = time.monotonic() + (timeout or 3600)
            self._result = None
            self.app.service.submit(lambda s: s.start_decode())
            self._start_ticking()
        self._render()

    # ---------------------------------------------------------------- drawing
    def _render(self) -> None:
        t, ui = self.ui.theme, self.ui
        state = self.app.service.status.state
        hold = self.app.config.hold_seconds
        if self._result and hold and time.monotonic() - self._shown_at > hold:
            self._result = None
        if self._scanning_until and time.monotonic() > self._scanning_until:
            self._scanning_until = 0.0

        self.bar.place_forget()
        if state in ("disconnected", "no_response") and not self._result:
            colour = t.bad
            self._set("SCANNER OFFLINE", colour,
                      "Not connected" if state == "disconnected" else "Not responding",
                      self.app.service.status.detail, t.muted, ui.dp(24))
        elif self._result:
            colour = t.good
            self._set("SCANNED CODE", colour, self._result.text,
                      "Read at " + time.strftime("%H:%M:%S", time.localtime(self._result.timestamp)), t.text)
            if hold:
                self._draw_countdown(colour, hold)
        elif self._scanning_until:
            colour = t.warn
            self._set("SCANNING…", colour, "Hold the code in front of the scanner", "Tap to stop", t.text, ui.dp(24))
        else:
            colour = t.accent
            hint = "Tap here to scan" if self._touch_mode() else "Scan a barcode"
            self._set("READY", colour, hint, "", t.muted, ui.dp(28))
        self.border.configure(bg=colour)

    def _set(self, caption, caption_colour, code, detail, code_colour, fixed_px=None) -> None:
        self.caption.configure(text=caption, fg=caption_colour)
        self.detail.configure(text=detail)
        width = max(50, int(self.card.winfo_width() * 0.92))
        height = max(30, int(self.card.winfo_height() * 0.55))
        if fixed_px:
            font = self.ui.font_px(fixed_px)
            self.code.configure(text=code, font=font, fg=code_colour, wraplength=width)
        else:
            key = (code, self.app.config.text_size, width, height)
            if key != getattr(self, "_fit_key", None):      # fitting is slow: only redo on change
                self._fit_key, self._fit = key, fit_text(self.ui, code, self.app.config.text_size or 400,
                                                         width, height)
            text, font = self._fit
            self.code.configure(text=text, font=font, fg=code_colour, wraplength=0)

    def _draw_countdown(self, colour: str, hold: int) -> None:
        w = int(self.card.winfo_width() * 0.6)
        left = max(0.0, 1 - (time.monotonic() - self._shown_at) / hold)
        self.bar.configure(width=w)
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, w, self.ui.dp(4), fill=self.ui.theme.input_bg, width=0)
        self.bar.create_rectangle(0, 0, int(w * left), self.ui.dp(4), fill=colour, width=0)
        self.bar.place(relx=0.5, rely=1.0, y=-self.ui.dp(20), anchor="s")

    def _start_ticking(self) -> None:
        if self._tick is None:
            self._tick = self.after(50, self._on_tick)

    def _on_tick(self) -> None:
        self._tick = None
        self._render()
        if self._result or self._scanning_until:
            self._start_ticking()


def fit_text(ui: Ui, text: str, max_px: int, width: int, height: int, min_px: int = 10):
    """Biggest font (<= max_px) at which ``text`` fits in width x height.
    Long codes are wrapped onto several lines. Returns (wrapped_text, font)."""
    lo, hi, best = min_px, max(min_px, max_px), None
    while lo <= hi:                                  # binary search on the font size
        mid = (lo + hi) // 2
        font = ui.font_px(mid)
        lines = wrap_chars(text, font, width)
        if len(lines) * font.metrics("linespace") <= height:
            best, lo = (lines, font), mid + 1
        else:
            hi = mid - 1
    lines, font = best or (wrap_chars(text, ui.font_px(min_px), width), ui.font_px(min_px))
    return "\n".join(lines), font


def wrap_chars(text: str, font, width: int):
    """Split text into lines no wider than ``width`` (barcodes have no spaces,
    so this breaks between characters)."""
    lines, line = [], ""
    for ch in text:
        if line and font.measure(line + ch) > width:
            lines.append(line)
            line = ""
        line += ch
    return lines + [line] if line else lines or [""]
