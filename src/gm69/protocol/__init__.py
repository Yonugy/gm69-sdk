"""Wire protocol: SSI framing, parameter table and stream parsing. Pure Python, no I/O."""
from . import params, ssi
from .parser import ScanResult, StreamParser
from .ssi import Frame, Opcode, Param

__all__ = ["params", "ssi", "Frame", "Opcode", "Param", "ScanResult", "StreamParser"]
