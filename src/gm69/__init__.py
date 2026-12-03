"""GM69 barcode scanner SDK (Zebra SSI protocol).

    from gm69 import Scanner, ReadMode

    with Scanner("COM3") as s:                 # or "/dev/ttyACM0" on Linux
        s.set_read_mode(ReadMode.CONTINUOUS)
        s.on_scan(lambda r: print(r.text))
"""
from .enums import BaudRate, DuplicateFilter, LightMode, ReadMode, Sensitivity, Symbology, Volume
from .exceptions import CommandError, ConnectionError, GM69Error, ProtocolError, TimeoutError
from .protocol.parser import ScanResult
from .scanner import Scanner
from .settings import ScannerSettings

__version__ = "0.2.0"

__all__ = [
    "Scanner", "ScannerSettings", "ScanResult",
    "ReadMode", "LightMode", "Volume", "Sensitivity", "DuplicateFilter", "BaudRate", "Symbology",
    "GM69Error", "ConnectionError", "TimeoutError", "ProtocolError", "CommandError",
]
