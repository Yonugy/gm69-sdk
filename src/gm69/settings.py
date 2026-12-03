"""Scanner settings: the ScannerSettings snapshot and the table that maps each
setting to its SSI parameter.

To add a setting:
  1. add its parameter to ``protocol/params.py``
  2. add a field to ``ScannerSettings``
  3. add one line to ``SETTINGS`` below (and, if you like, a set_xxx() method on Scanner)
"""
from dataclasses import dataclass, fields
from typing import Any, Callable, Dict, Optional, Tuple

from .enums import BaudRate, DuplicateFilter, LightMode, ReadMode, Sensitivity, Volume
from .protocol import params as P
from .protocol.ssi import Param


@dataclass
class ScannerSettings:
    """Snapshot of the scanner's settings. ``None`` means "not known"."""
    # Scan
    read_mode: Optional[ReadMode] = None
    duplicate_filter: Optional[DuplicateFilter] = None
    scan_timeout: Optional[int] = None            # seconds: 3, 5, 10, 20, or 0 = never
    pause_between_reads: Optional[float] = None   # seconds, continuous mode
    sensitivity: Optional[Sensitivity] = None     # auto-sense mode
    autosense_wait: Optional[float] = None        # seconds, auto-sense mode
    codes_1d: Optional[bool] = None
    codes_qr: Optional[bool] = None
    codes_datamatrix: Optional[bool] = None
    codes_pdf417: Optional[bool] = None
    # Lights
    illumination: Optional[LightMode] = None
    aiming: Optional[LightMode] = None
    aimer_blink: Optional[bool] = None
    good_read_led: Optional[bool] = None
    # Sound
    volume: Optional[Volume] = None
    good_read_beep: Optional[bool] = None
    power_on_beep: Optional[bool] = None
    mute: Optional[bool] = None
    # System
    baud_rate: Optional[BaudRate] = None
    setup_barcodes: Optional[bool] = None

    def known(self) -> Dict[str, Any]:
        """Only the settings whose value is known."""
        return {f.name: getattr(self, f.name) for f in fields(self) if getattr(self, f.name) is not None}


@dataclass(frozen=True)
class Setting:
    name: str                                         # field name in ScannerSettings
    params: Tuple[Param, ...]                         # parameters to ask for when reading
    encode: Callable[[Any], Tuple[Param, int]]        # value -> (parameter, byte)
    decode: Callable[[Param, int], Any]               # (parameter, byte) -> value, or None


def _choice(name: str, param: Param, table: Dict[Any, int]) -> Setting:
    """A setting with a fixed list of choices; ``table`` maps each choice to its byte."""
    reverse = {v: k for k, v in table.items()}

    def encode(value):
        if value not in table:
            raise ValueError(f"{name}: {value!r} is not one of {list(table)}")
        return param, table[value]

    return Setting(name, (param,), encode, lambda p, b: reverse.get(b) if p == param else None)


def _enum(name: str, param: Param, enum_cls) -> Setting:
    return _choice(name, param, {m: m.value for m in enum_cls})


def _switch(name: str, param: Param, on: int = 1, off: int = 0) -> Setting:
    return _choice(name, param, {True: on, False: off})


def _tenths(name: str, param: Param) -> Setting:
    """Seconds, stored by the scanner in 0.1 s units (0 - 25.5 s)."""
    def encode(seconds):
        units = round(float(seconds) * 10)
        if not 0 <= units <= 255:
            raise ValueError(f"{name}: must be 0 - 25.5 seconds")
        return param, units

    return Setting(name, (param,), encode, lambda p, b: b / 10 if p == param else None)


# Duplicate filter: 0.5 s lives in its own parameter, the rest share one.
_DUP_QUICK = {DuplicateFilter.OFF: 0x00, DuplicateFilter.ONE_SECOND: 0x01, DuplicateFilter.THREE_SECONDS: 0x03,
              DuplicateFilter.FIVE_SECONDS: 0x05, DuplicateFilter.SEVEN_SECONDS: 0x07, DuplicateFilter.ONCE: 0x09}
_DUP_QUICK_REV = {v: k for k, v in _DUP_QUICK.items()}


def _dup_encode(value):
    if value is DuplicateFilter.HALF_SECOND:
        return P.DUPLICATE_FILTER_HALF_S, 0x05
    if value not in _DUP_QUICK:
        raise ValueError(f"duplicate_filter: {value!r} is not a DuplicateFilter")
    return P.DUPLICATE_FILTER, _DUP_QUICK[value]


def _dup_decode(param, byte):
    if param == P.DUPLICATE_FILTER:
        return _DUP_QUICK_REV.get(byte)
    if param == P.DUPLICATE_FILTER_HALF_S and byte == 0x05:
        return DuplicateFilter.HALF_SECOND
    return None


SETTINGS: Tuple[Setting, ...] = (
    _enum("read_mode", P.READ_MODE, ReadMode),
    # Ask for the 0.5 s parameter first, so the quick one wins when both are reported
    # (same order as the YonuKiosk C app).
    Setting("duplicate_filter", (P.DUPLICATE_FILTER_HALF_S, P.DUPLICATE_FILTER), _dup_encode, _dup_decode),
    _choice("scan_timeout", P.SCAN_TIMEOUT, {3: 0x03, 5: 0x05, 10: 0x0A, 20: 0x0C, 0: 0x00}),
    _tenths("pause_between_reads", P.PAUSE_BETWEEN_READS),
    _enum("sensitivity", P.SENSITIVITY, Sensitivity),
    _tenths("autosense_wait", P.AUTOSENSE_WAIT),
    _switch("codes_1d", P.CODES_1D),
    _switch("codes_qr", P.CODES_QR),
    _switch("codes_datamatrix", P.CODES_DATAMATRIX),
    _switch("codes_pdf417", P.CODES_PDF417),
    _enum("illumination", P.ILLUMINATION, LightMode),
    _enum("aiming", P.AIMING, LightMode),
    _switch("aimer_blink", P.AIMER_BLINK, on=0x00, off=0x01),
    _switch("good_read_led", P.GOOD_READ_LED),
    _enum("volume", P.VOLUME, Volume),
    _switch("good_read_beep", P.GOOD_READ_BEEP),
    _switch("power_on_beep", P.POWER_ON_BEEP),
    _switch("mute", P.MUTE),
    _choice("baud_rate", P.BAUD_RATE, {BaudRate.B9600: 0x06, BaudRate.B19200: 0x07, BaudRate.B38400: 0x08,
                                       BaudRate.B57600: 0x09, BaudRate.B115200: 0x0A}),
    _switch("setup_barcodes", P.SETUP_BARCODES),
)

SETTINGS_BY_NAME: Dict[str, Setting] = {s.name: s for s in SETTINGS}
