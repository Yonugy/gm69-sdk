"""What the settings screen shows, written as data.

To add a setting: add a row to the right section below. ``key`` is a field of
gm69.ScannerSettings (target="scanner") or of config.AppConfig (target="app").
Conditions and dynamic text are small functions that get the settings screen,
so they can look at ``ctx.scanner`` (ScannerSettings) and ``ctx.config`` (AppConfig).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

import gm69
from gm69 import BaudRate, DuplicateFilter, LightMode, ReadMode, Sensitivity, Volume

from theme import THEMES

Text = Union[str, Callable[[object], str]]           # fixed text, or computed from ctx
Condition = Optional[Callable[[object], bool]]


@dataclass
class Choice:
    key: str
    title: str
    options: Sequence[Tuple[str, object]]             # (button label, value)
    subtitle: Text = ""
    columns: Optional[int] = None                     # buttons per row (default: all in one row)
    describe: Dict[object, str] = field(default_factory=dict)  # extra text for the selected option
    target: str = "scanner"
    enabled_if: Condition = None


@dataclass
class Switch:
    key: str
    title: str
    subtitle: Text = ""
    target: str = "scanner"
    enabled_if: Condition = None


@dataclass
class Action:
    title: str
    subtitle: Text
    button: str
    handler: str                                      # name of a method on SettingsScreen
    danger: bool = False


@dataclass
class Info:
    title: str
    text: Text


@dataclass
class Preview:
    """Small copy of the kiosk card, showing the current display settings."""


Row = Union[Choice, Switch, Action, Info, Preview]


@dataclass
class Section:
    title: str
    rows: List[Row]
    note: str = ""                                    # text at the top of the card
    visible_if: Condition = None


@dataclass
class Page:
    name: str
    icon: str
    sections: List[Section]


def _duplicate_text(ctx) -> str:
    value = ctx.scanner.duplicate_filter
    if value is DuplicateFilter.OFF:
        return "Every read is reported, even repeats of the same code."
    if value is DuplicateFilter.ONCE:
        return "A code is reported once, then ignored until a different code is read."
    if value is None:
        return "How long the same code is ignored after it is read."
    return f"The same code is ignored for {value.value.replace('s', ' s')} after it is read."


def _not_muted(ctx) -> bool:
    return not ctx.scanner.mute


def _connection_text(ctx) -> str:
    status = ctx.app.service.status
    if status.state == "disconnected":
        return "Disconnected. Plug the scanner in; it reconnects by itself."
    if status.state == "no_response":
        return "The port is open but the scanner isn't answering. Check its cable and power."
    return f"Connected to {ctx.app.service.port_label} at {ctx.config.baudrate} baud, 8N1. {ctx.sync_text}"


PAGES: List[Page] = [
    Page("Scan", "◎", [
        Section("Read mode", [
            Choice("read_mode", "", [("Trigger", ReadMode.TRIGGER), ("Hold", ReadMode.HOLD),
                                     ("Continuous", ReadMode.CONTINUOUS), ("Auto-sense", ReadMode.AUTO_SENSE),
                                     ("Touch screen", ReadMode.HOST)], columns=2, describe={
                ReadMode.TRIGGER: "Press the trigger once to read one code.",
                ReadMode.HOLD: "Keeps scanning while the trigger is held down.",
                ReadMode.CONTINUOUS: "Always scanning. Best for hands-free kiosks.",
                ReadMode.AUTO_SENSE: "Starts scanning when something is held in front of it.",
                ReadMode.HOST: "Tap the kiosk screen to start scanning, tap again to stop. No button needed.",
            }),
        ]),
        Section("Continuous mode", [
            Choice("pause_between_reads", "Pause between reads", [("0s", 0.0), ("0.5s", 0.5), ("1s", 1.0),
                                                                  ("2s", 2.0), ("3s", 3.0)],
                   "Rest time before looking for the next code"),
        ], visible_if=lambda ctx: ctx.scanner.read_mode is ReadMode.CONTINUOUS),
        Section("Auto-sense", [
            Choice("sensitivity", "Sensitivity", [("High", Sensitivity.HIGH), ("Medium", Sensitivity.MEDIUM),
                                                  ("Low", Sensitivity.LOW)],
                   "How easily something in front of the scanner starts a scan"),
            Choice("autosense_wait", "Wait before reading", [("0.3s", 0.3), ("0.5s", 0.5), ("1s", 1.0)],
                   "How long it must be still before reading"),
        ], visible_if=lambda ctx: ctx.scanner.read_mode is ReadMode.AUTO_SENSE),
        Section("Timing", [
            Choice("scan_timeout", "Give up after", [("3s", 3), ("5s", 5), ("10s", 10), ("20s", 20), ("Never", 0)],
                   "How long to keep trying to read one code"),
        ]),
        Section("Duplicate filter", [
            Choice("duplicate_filter", "", [("Off", DuplicateFilter.OFF), ("0.5s", DuplicateFilter.HALF_SECOND),
                                            ("1s", DuplicateFilter.ONE_SECOND), ("3s", DuplicateFilter.THREE_SECONDS),
                                            ("5s", DuplicateFilter.FIVE_SECONDS),
                                            ("7s", DuplicateFilter.SEVEN_SECONDS), ("Once", DuplicateFilter.ONCE)],
                   _duplicate_text, columns=4),
        ]),
        Section("Barcode types", [
            Switch("codes_1d", "1D barcodes", "EAN, UPC, Code 128, Code 39 and others"),
            Switch("codes_qr", "QR Code", "Phones, tickets, payment codes"),
            Switch("codes_datamatrix", "Data Matrix", "Small square codes on parts and labels"),
            Switch("codes_pdf417", "PDF417", "ID cards, boarding passes"),
        ], note="Turn off types you don't use. Fewer types means fewer wrong reads."),
    ]),
    Page("Lights", "☀", [
        Section("Illumination", [
            Choice("illumination", "", [("Auto", LightMode.AUTO), ("On", LightMode.ON), ("Off", LightMode.OFF)],
                   describe={LightMode.AUTO: "Lights the code only while reading. Saves power.",
                             LightMode.ON: "Always lit. Helps in dark places, uses more power.",
                             LightMode.OFF: "Never lit. Use only with bright, even lighting."}),
        ]),
        Section("Aiming light", [
            Choice("aiming", "", [("Auto", LightMode.AUTO), ("On", LightMode.ON), ("Off", LightMode.OFF)],
                   describe={LightMode.AUTO: "Shows the red aiming line only while reading.",
                             LightMode.ON: "Red aiming line always visible, so people know where to hold the code.",
                             LightMode.OFF: "No aiming line."}),
            Switch("aimer_blink", "Blink aiming light", "Blinks to catch attention. Not available when off.",
                   enabled_if=lambda ctx: ctx.scanner.aiming is not LightMode.OFF),
        ]),
        Section("Feedback", [
            Switch("good_read_led", "Good-read light", "Lights up briefly when a code is read"),
        ]),
    ]),
    Page("Sound", "♪", [
        Section("Silent mode", [
            Switch("mute", "Mute all sounds",
                   lambda ctx: "The scanner is silent. Your volume and beep settings are kept for when you unmute."
                   if ctx.scanner.mute else "Silences every scanner sound at once, without changing the settings below."),
        ]),
        Section("Beeps", [
            Choice("volume", "Volume", [("Low", Volume.LOW), ("Medium", Volume.MEDIUM), ("High", Volume.HIGH)],
                   enabled_if=_not_muted),
            Switch("good_read_beep", "Beep on good read", "Beep each time a code is read", enabled_if=_not_muted),
            Switch("power_on_beep", "Beep at power-on", "Beep when the scanner switches on", enabled_if=_not_muted),
        ]),
    ]),
    Page("Display", "▣", [
        Section("Preview", [Preview()]),
        Section("Theme", [
            Choice("theme", "", [(name, name) for name in THEMES], columns=3, target="app"),
        ]),
        Section("Text & timing", [
            Choice("text_size", "Text size", [("Auto", 0), ("24", 24), ("32", 32), ("48", 48), ("64", 64),
                                              ("80", 80)],
                   "Size of the scanned code. Auto makes it as big as the screen allows.", columns=3, target="app"),
            Choice("hold_seconds", "Show result for", [("2 s", 2), ("4 s", 4), ("8 s", 8), ("Keep", 0)],
                   "How long a scanned code stays on screen", target="app"),
            Action("Display defaults", "Default theme, text size and hold time", "Restore", "restore_display"),
        ]),
    ]),
    Page("System", "⚙", [
        Section("Connection", [
            Info("Scanner port", _connection_text),
            Choice("baud_rate", "Baud rate", [(str(b.value), b) for b in BaudRate],
                   "Speed of the serial link. 9600 is the factory setting.", columns=3),
            Action("Read from scanner", "Ask the scanner for its current settings", "Read", "read_from_scanner"),
        ]),
        Section("Scanner", [
            Switch("setup_barcodes", "Setup barcodes",
                   "Lets setup barcodes from the manual change scanner settings. "
                   "Turn off so customers can't change them."),
            Action("Factory reset", "Put all scanner settings back to factory values", "Reset",
                   "factory_reset", danger=True),
        ]),
        Section("About", [
            Info("YonuKiosk (Python sample)", f"GM69 SDK {gm69.__version__}  |  Tkinter"),
        ]),
    ]),
]
