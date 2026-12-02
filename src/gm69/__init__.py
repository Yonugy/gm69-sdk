"""GM69 barcode scanner SDK.

Direct (this process owns the serial port)::

    from gm69 import Scanner
    s = Scanner("/dev/ttyACM0").open()

Through the gm69d bridge daemon (daemon owns the port, many clients)::

    from gm69 import RemoteScanner
    s = RemoteScanner("/run/gm69/gm69.sock").open()

Both expose the same methods.
"""
from .enums import AimingMode, LightingMode, ScanMode
from .exceptions import CommandError, ConnectionError, GM69Error, ProtocolError, TimeoutError
from .protocol.parser import ScanResult
from .scanner import Scanner
from .bridge.client import RemoteScanner

__version__ = "0.1.0"

__all__ = [
    "Scanner", "RemoteScanner", "ScanResult",
    "ScanMode", "LightingMode", "AimingMode",
    "GM69Error", "ConnectionError", "TimeoutError", "ProtocolError", "CommandError",
]
