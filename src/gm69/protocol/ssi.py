"""Zebra SSI (Simple Serial Interface) framing, as used by the GM69.

Every SSI message looks like::

    [len] [opcode] [source] [status] [payload ...] [chk_hi] [chk_lo]

* ``len`` counts every byte except the two checksum bytes (including itself).
* ``source`` is 0x04 for messages from the host, 0x00 for messages from the scanner.
* The checksum is the two's complement of the 16-bit sum of all other bytes.

Parameters are written as ``[prefix] number value``. The prefix (0xF0-0xF3) is
only present for extended parameters.

Reference: GM69 user manual, Appendix 6 "Serial Port Instruction".
"""
from dataclasses import dataclass
from typing import Iterable, List, Tuple

from ..exceptions import ProtocolError

SOURCE_HOST = 0x04
SOURCE_SCANNER = 0x00

STATUS_PERMANENT = 0x08   # PARAM_SEND: keep the change after power-off
BEEP_NONE = 0x00

WAKE_BYTE = b"\x00"       # sent before a command: the scanner may be asleep between reads

PREFIXES = range(0xF0, 0xF4)


class Opcode:
    PARAM_SEND = 0xC6      # host -> scanner: change settings; scanner -> host: current values
    PARAM_REQUEST = 0xC7   # host -> scanner: ask for current values
    CMD_ACK = 0xD0
    CMD_NAK = 0xD1
    START_DECODE = 0xE4    # host mode only
    STOP_DECODE = 0xE5
    REPLY_REVISION = 0xA4

    ALL = frozenset({PARAM_SEND, PARAM_REQUEST, CMD_ACK, CMD_NAK, REPLY_REVISION})


@dataclass(frozen=True)
class Param:
    """One scanner parameter address: optional prefix (0 = none) and number."""
    number: int
    prefix: int = 0

    def encode(self) -> bytes:
        return bytes([self.prefix, self.number]) if self.prefix else bytes([self.number])

    def __repr__(self) -> str:
        return f"Param({self.prefix:02X} {self.number:02X})" if self.prefix else f"Param({self.number:02X})"


def checksum(data: bytes) -> bytes:
    return ((0x10000 - sum(data)) & 0xFFFF).to_bytes(2, "big")


def build_frame(opcode: int, payload: bytes = b"", status: int = 0x00, source: int = SOURCE_HOST) -> bytes:
    body = bytes([4 + len(payload), opcode, source, status]) + payload
    return body + checksum(body)


# ---------------------------------------------------------------- host commands
def param_send(param: Param, value: int, permanent: bool = True) -> bytes:
    """Change one setting, e.g. ``param_send(Param(0x8A), 0x04)``."""
    status = STATUS_PERMANENT if permanent else 0x00
    return build_frame(Opcode.PARAM_SEND, bytes([BEEP_NONE]) + param.encode() + bytes([value]), status)


def param_request(params: Iterable[Param]) -> bytes:
    """Ask the scanner for the current values of ``params``."""
    return build_frame(Opcode.PARAM_REQUEST, b"".join(p.encode() for p in params))


def start_decode() -> bytes:
    return build_frame(Opcode.START_DECODE)


def stop_decode() -> bytes:
    return build_frame(Opcode.STOP_DECODE)


def ack() -> bytes:
    return build_frame(Opcode.CMD_ACK)


# ---------------------------------------------------------------- parsing
@dataclass(frozen=True)
class Frame:
    """A checksum-valid SSI message received from the scanner."""
    opcode: int
    source: int
    status: int
    payload: bytes

    @property
    def is_ack(self) -> bool:
        return self.opcode == Opcode.CMD_ACK

    @property
    def is_nak(self) -> bool:
        return self.opcode == Opcode.CMD_NAK

    def param_values(self) -> List[Tuple[Param, int]]:
        """Decode a PARAM_SEND reply: ``[beep] ([prefix] param value)*``."""
        if self.opcode != Opcode.PARAM_SEND:
            return []
        out, data, k = [], self.payload, 1  # payload[0] is the beep code
        while k < len(data):
            prefix = 0
            if data[k] in PREFIXES:
                prefix, k = data[k], k + 1
            if k + 2 > len(data):
                break
            out.append((Param(data[k], prefix), data[k + 1]))
            k += 2
        return out


def decode_frame(raw: bytes) -> Frame:
    if len(raw) < 6 or raw[0] + 2 != len(raw):
        raise ProtocolError(f"bad SSI length: {raw.hex(' ')}")
    if checksum(raw[:-2]) != raw[-2:]:
        raise ProtocolError(f"bad SSI checksum: {raw.hex(' ')}")
    return Frame(opcode=raw[1], source=raw[2], status=raw[3], payload=bytes(raw[4:-2]))


def could_start_frame(first: int, second: int) -> bool:
    """True if these two bytes look like the start of an SSI message."""
    return 0x04 <= first <= 0x50 and second in Opcode.ALL
