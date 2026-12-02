"""GM69 barcode scanner SDK.

    from gm69 import Scanner, ScanMode

    with Scanner("/dev/ttyACM0") as s:
        s.set_scan_mode(ScanMode.COMMAND)
        s.on_scan(lambda r: print(r.text))
        s.trigger_scan()
"""
from .enums import AimingMode, LightingMode, ScanMode
from .exceptions import CommandError, ConnectionError, GM69Error, ProtocolError, TimeoutError
from .protocol.parser import ScanResult
from .scanner import Scanner

__version__ = "0.1.0"

__all__ = [
    "Scanner", "ScanResult",
    "ScanMode", "LightingMode", "AimingMode",
    "GM69Error", "ConnectionError", "TimeoutError", "ProtocolError", "CommandError",
]
