"""Small, themed, touch-friendly widgets built from plain tkinter.

Every widget takes ``ui`` (theme.Ui) for colours and sizes. Controls are at
least 48 dp tall so they are easy to hit on a touch screen.
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional, Sequence, Tuple

from theme import Ui, blend

Option = Tuple[str, object]          # (label, value)


def on_tap(widget: tk.Widget, action: Callable[[], None]) -> None:
    """Run ``action`` when the widget (or its children) is tapped, but not when
    the tap was the end of a scroll drag."""
    def release(event):
        if not getattr(event.widget.winfo_toplevel(), "_dragged", False):
            action()
    for w in _descendants(widget):
        w.bind("<ButtonRelease-1>", release)


class Segmented(tk.Frame):
    """A row (or grid) of buttons where exactly one is selected."""

    def __init__(self, parent, ui: Ui, options: Sequence[Option], selected, on_select: Callable[[object], None],
                 columns: Optional[int] = None, enabled: bool = True):
        t = ui.theme
        super().__init__(parent, bg=t.input_bg, padx=ui.dp(4), pady=ui.dp(4))
        columns = columns or len(options)
        for i, (label, value) in enumerate(options):
            is_sel = value == selected
            fg = t.on_accent if is_sel else (t.text if enabled else t.muted)
            cell = tk.Frame(self, bg=t.accent if is_sel else t.input_bg, height=ui.dp(44))
            cell.grid(row=i // columns, column=i % columns, sticky="nsew", padx=ui.dp(2), pady=ui.dp(2))
            cell.pack_propagate(False)
            tk.Label(cell, text=label, bg=cell["bg"], fg=fg, font=ui.font(14)).pack(expand=True)
            if enabled and not is_sel:
                on_tap(cell, lambda v=value: on_select(v))
        for c in range(columns):
            self.grid_columnconfigure(c, weight=1, uniform="seg")


class Toggle(tk.Canvas):
    """An on/off switch."""

    def __init__(self, parent, ui: Ui, value: Optional[bool], on_change: Callable[[bool], None], enabled=True):
        t = ui.theme
        w, h = ui.dp(52), ui.dp(30)
        super().__init__(parent, width=w, height=h, bg=parent["bg"], highlightthickness=0)
        on = bool(value)
        track = t.accent if on else blend(t.muted, t.surface, 0.5)
        if not enabled:
            track = blend(track, t.surface, 0.6)
        r = h // 2
        self.create_oval(0, 0, h, h, fill=track, outline=track)
        self.create_oval(w - h, 0, w, h, fill=track, outline=track)
        self.create_rectangle(r, 0, w - r, h, fill=track, outline=track)
        x = w - h if on else 0
        pad = ui.dp(3)
        self.create_oval(x + pad, pad, x + h - pad, h - pad, fill="#FFFFFF", outline="")
        if enabled:
            on_tap(self, lambda: on_change(not on))


class Button(tk.Frame):
    """A flat button with a fixed height (default 48 dp)."""

    def __init__(self, parent, ui: Ui, text: str, action: Callable[[], None], kind: str = "normal",
                 height_dp: int = 48, font_dp: int = 14):
        t = ui.theme
        bg = {"normal": blend(t.surface, t.text, 0.08), "accent": t.accent, "danger": t.bad}[kind]
        fg = t.text if kind == "normal" else ("#FFFFFF" if kind == "danger" and not t.is_light else t.on_accent)
        if kind == "danger":
            fg = "#FFFFFF" if t.is_light else "#1E1E2E"
        super().__init__(parent, bg=bg, height=ui.dp(height_dp), padx=ui.dp(16))
        self.pack_propagate(False)
        self.label = tk.Label(self, text=text, bg=bg, fg=fg, font=ui.font(font_dp))
        self.label.pack(expand=True)
        self.configure(width=self.label.winfo_reqwidth() + ui.dp(32))
        on_tap(self, action)


class StatusChip(tk.Frame):
    """Coloured dot + text, e.g. "Scanner ready". Tap to re-check."""

    def __init__(self, parent, ui: Ui, on_tap_action: Callable[[], None]):
        super().__init__(parent, bg=blend(ui.theme.bg, ui.theme.surface, 0.6), padx=ui.dp(12), pady=ui.dp(6))
        self.ui = ui
        size = ui.dp(12)
        self.dot = tk.Canvas(self, width=size, height=size, bg=self["bg"], highlightthickness=0)
        self.dot.pack(side="left", padx=(0, ui.dp(8)))
        self.label = tk.Label(self, bg=self["bg"], fg=ui.theme.text, font=ui.font(13))
        self.label.pack(side="left")
        on_tap(self, on_tap_action)

    def show(self, text: str, colour: str) -> None:
        self.label.configure(text=text)
        s = int(self.dot["width"])
        self.dot.delete("all")
        self.dot.create_oval(1, 1, s - 1, s - 1, fill=colour, outline=colour)


class Toast:
    """Short message at the bottom of the window that disappears by itself."""

    def __init__(self, root: tk.Misc, ui: Ui):
        self.root, self.ui = root, ui
        self.frame: Optional[tk.Frame] = None
        self._after = None

    def show(self, text: str, kind: str = "ok", seconds: float = 2.5) -> None:
        t = self.ui.theme
        colour = {"ok": t.good, "warn": t.warn, "error": t.bad}[kind]
        icon = {"ok": "✓", "warn": "!", "error": "✕"}[kind]
        self.hide()
        bg = blend(t.surface, t.text, 0.12)
        self.frame = tk.Frame(self.root, bg=bg, highlightthickness=0)
        tk.Frame(self.frame, bg=colour, width=self.ui.dp(4)).pack(side="left", fill="y")
        tk.Label(self.frame, text=f" {icon}  {text}", bg=bg, fg=t.text, font=self.ui.font(14),
                 padx=self.ui.dp(14), pady=self.ui.dp(10)).pack(side="left")
        self.frame.place(relx=0.5, rely=1.0, y=-self.ui.dp(16), anchor="s")
        self._after = self.root.after(int(seconds * 1000), self.hide)

    def hide(self) -> None:
        if self._after:
            self.root.after_cancel(self._after)
            self._after = None
        if self.frame:
            self.frame.destroy()
            self.frame = None


def confirm(root: tk.Misc, ui: Ui, title: str, message: str, ok_text: str,
            on_ok: Callable[[], None], danger: bool = False) -> None:
    """Themed yes/no dialog drawn over the whole window."""
    t = ui.theme
    overlay = tk.Frame(root, bg=blend(t.bg, "#000000", 0.5))
    overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
    box = tk.Frame(overlay, bg=t.surface, padx=ui.dp(20), pady=ui.dp(18))
    box.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.8)
    tk.Label(box, text=title, bg=t.surface, fg=t.text, font=ui.font(18, "bold"), anchor="w").pack(fill="x")
    msg = tk.Label(box, text=message, bg=t.surface, fg=t.muted, font=ui.font(14), justify="left", anchor="w")
    msg.pack(fill="x", pady=(ui.dp(8), ui.dp(16)))
    autowrap(msg)
    buttons = tk.Frame(box, bg=t.surface)
    buttons.pack(fill="x")

    def ok():
        overlay.destroy()
        on_ok()

    Button(buttons, ui, ok_text, ok, kind="danger" if danger else "accent").pack(side="right")
    Button(buttons, ui, "Cancel", overlay.destroy).pack(side="right", padx=ui.dp(8))


def autowrap(label: tk.Label) -> None:
    """Wrap the label's text to whatever width it gets.

    width=1 stops the label from asking for room, so its width comes only from
    the layout. Otherwise wrapping changes the width, which changes the wrapping...
    and tkinter loops forever on two-column pages."""
    label.configure(width=1)

    def resized(event):
        wrap = max(1, event.width - 4)
        if abs(int(label.cget("wraplength")) - wrap) > 2:
            label.configure(wraplength=wrap)

    label.bind("<Configure>", resized)


class ScrollPage(tk.Frame):
    """A vertically scrolling area that works with the mouse wheel and by
    dragging with a finger. Put content in ``self.body``."""

    def __init__(self, parent, bg: str):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self._start_y = 0

    def enable_scrolling(self) -> None:
        """Call after the content is built, so every child gets the bindings."""
        for w in _descendants(self.canvas):
            w.bind("<ButtonPress-1>", self._press, add="+")
            w.bind("<B1-Motion>", self._drag, add="+")
            w.bind("<MouseWheel>", self._wheel, add="+")                     # Windows / macOS
            w.bind("<Button-4>", lambda e: self._scroll(-1), add="+")       # Linux
            w.bind("<Button-5>", lambda e: self._scroll(1), add="+")

    def _fits(self) -> bool:
        return self.body.winfo_height() <= self.canvas.winfo_height()

    def _press(self, event) -> None:
        event.widget.winfo_toplevel()._dragged = False
        self._start_y = event.y_root
        self.canvas.scan_mark(0, event.y_root)

    def _drag(self, event) -> None:
        if abs(event.y_root - self._start_y) > 8 and not self._fits():
            event.widget.winfo_toplevel()._dragged = True
            self.canvas.scan_dragto(0, event.y_root, gain=1)
            self._clamp()

    def _wheel(self, event) -> None:
        self._scroll(-1 if event.delta > 0 else 1)

    def _scroll(self, direction: int) -> None:
        if not self._fits():
            self.canvas.yview_scroll(direction * 3, "units")
            self._clamp()

    def _clamp(self) -> None:
        top, bottom = self.canvas.yview()
        if top < 0:
            self.canvas.yview_moveto(0)
        elif bottom > 1:
            self.canvas.yview_moveto(1 - (bottom - top))


def _descendants(w: tk.Misc) -> List[tk.Misc]:
    out = [w]
    for child in w.winfo_children():
        out += _descendants(child)
    return out
