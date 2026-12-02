"""GM69 serial command framing.

Command (host -> scanner)::

    7E 00 | type | lens | addr_hi addr_lo | data[lens] | crc_hi crc_lo

Response (scanner -> host)::

    02 00 | status | lens | data[lens] | crc_hi crc_lo

CRC is CRC-16/CCITT (XModem: poly 0x1021, init 0x0000) over everything after the
2-byte header. The scanner also accepts the magic CRC ``AB CD`` meaning "don't check".
"""
from dataclasses import dataclass
from enum import IntEnum

from ..exceptions import ProtocolError

CMD_HEADER = b"\x7e\x00"
RSP_HEADER = b"\x02\x00"
NO_CRC = b"\xab\xcd"
STATUS_OK = 0x00


class CmdType(IntEnum):
    READ = 0x07
    WRITE = 0x08
    SAVE = 0x09


def crc16_ccitt(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


@dataclass(frozen=True)
class Command:
    type: CmdType
    address: int
    data: bytes

    @classmethod
    def read(cls, address: int, count: int = 1) -> "Command":
        return cls(CmdType.READ, address, bytes([count]))

    @classmethod
    def write(cls, address: int, data: bytes) -> "Command":
        return cls(CmdType.WRITE, address, bytes(data))

    @classmethod
    def save(cls) -> "Command":
        return cls(CmdType.SAVE, 0x0000, b"\x00")

    def encode(self, use_crc: bool = True) -> bytes:
        if not 0 < len(self.data) <= 0xFF:
            raise ValueError("data must be 1..255 bytes")
        body = bytes([self.type, len(self.data)]) + self.address.to_bytes(2, "big") + self.data
        crc = crc16_ccitt(body).to_bytes(2, "big") if use_crc else NO_CRC
        return CMD_HEADER + body + crc

    @classmethod
    def decode(cls, frame: bytes) -> "Command":
        """Decode a command frame (used by the simulator and tests)."""
        if len(frame) < 9 or frame[:2] != CMD_HEADER:
            raise ProtocolError(f"bad command frame: {frame.hex(' ')}")
        lens = frame[3]
        if len(frame) != 8 + lens:
            raise ProtocolError("command length mismatch")
        body, crc = frame[2:-2], frame[-2:]
        if crc != NO_CRC and crc != crc16_ccitt(body).to_bytes(2, "big"):
            raise ProtocolError("command CRC mismatch")
        return cls(CmdType(frame[2]), int.from_bytes(frame[4:6], "big"), bytes(frame[6:-2]))


@dataclass(frozen=True)
class Response:
    status: int
    data: bytes

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK

    def encode(self) -> bytes:
        body = bytes([self.status, len(self.data)]) + self.data
        return RSP_HEADER + body + crc16_ccitt(body).to_bytes(2, "big")
