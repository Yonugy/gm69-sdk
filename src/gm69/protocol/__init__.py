"""Wire protocol: framing, CRC, register map and stream parsing. Pure Python, no I/O."""
from .frame import Command, CmdType, Response, crc16_ccitt
from .parser import ScanResult, StreamParser
from . import registers

__all__ = ["Command", "CmdType", "Response", "crc16_ccitt", "ScanResult", "StreamParser", "registers"]
