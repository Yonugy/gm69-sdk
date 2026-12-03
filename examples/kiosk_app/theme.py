"""Colours, fonts and sizes. Everything visual that is shared lives here."""
from __future__ import annotations

import tkinter.font as tkfont
from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str        # screen background
    surface: str   # cards
    accent: str    # selected buttons, highlights
    text: str

    @property
    def is_light(self) -> bool:
        return _luminance(self.surface) > 0.5

    # Colours derived from the four above, so every theme stays readable
    @property
    def muted(self) -> str:
        return blend(self.text, self.surface, 0.45)

    @property
    def rail(self) -> str:
        return blend(self.bg, "#000000" if not self.is_light else "#FFFFFF", 0.25)

    @property
    def input_bg(self) -> str:
        return blend(self.bg, self.surface, 0.3)

    @property
    def divider(self) -> str:
        return blend(self.text, self.surface, 0.88)

    @property
    def on_accent(self) -> str:
        return "#FFFFFF" if _luminance(self.accent) < 0.45 else "#111111"

    @property
    def good(self) -> str:
        return "#15803D" if self.is_light else "#A6E3A1"

    @property
    def warn(self) -> str:
        return "#B45309" if self.is_light else "#F9E2AF"

    @property
    def bad(self) -> str:
        return "#B91C1C" if self.is_light else "#F38BA8"


THEMES = {t.name: t for t in (
    Theme("Mocha",    "#1E1E2E", "#2A2B3D", "#89B4FA", "#CDD6F4"),
    Theme("Midnight", "#000000", "#111827", "#22D3EE", "#F8FAFC"),
    Theme("Ocean",    "#0F172A", "#1E293B", "#38BDF8", "#E2E8F0"),
    Theme("Forest",   "#0C1A13", "#163326", "#4ADE80", "#E7F5EC"),
    Theme("Sunset",   "#2B1B24", "#3D2431", "#FB923C", "#FDECE2"),
    Theme("Paper",    "#F5F5F4", "#FFFFFF", "#2563EB", "#1C1917"),
)}
DEFAULT_THEME = "Mocha"


class Ui:
    """Theme + scale for the current window. Pass one of these to every widget.

    Sizes are given in dp: 1 dp = 1 px on a 3.5" 480x320 screen. Bigger screens
    get a gentle curve (800x480 = x1.3, 1280x800 = x1.9, 1920x1080 = x2.3), because
    people look at them from further away."""

    def __init__(self, root, theme: Theme, width: int, height: int):
        self.theme = theme
        factor = max(1.0, min(width / 480, height / 320))
        self.scale = factor ** 0.68
        self.family = _pick_family(root)
        self._fonts = {}

    def dp(self, value: float) -> int:
        return max(1, round(value * self.scale))

    def font(self, size_dp: float, weight: str = "normal") -> tkfont.Font:
        key = (self.dp(size_dp), weight)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=self.family, size=-key[0], weight=weight)
        return self._fonts[key]

    def font_px(self, px: int, weight: str = "normal") -> tkfont.Font:
        """Font of an exact pixel size (used to fit the scanned code)."""
        key = (px, weight)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=self.family, size=-px, weight=weight)
        return self._fonts[key]


def blend(a: str, b: str, t: float) -> str:
    """Mix colour a into b; t=0 gives a, t=1 gives b."""
    ca, cb = _rgb(a), _rgb(b)
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def _rgb(c: str):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _luminance(c: str) -> float:
    r, g, b = (x / 255 for x in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _pick_family(root) -> str:
    available = set(tkfont.families(root))
    for name in ("Inter", "Segoe UI", "Montserrat", "Helvetica Neue", "DejaVu Sans"):
        if name in available:
            return name
    return "TkDefaultFont"
