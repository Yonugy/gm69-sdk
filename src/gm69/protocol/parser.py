"""Splits the raw serial byte stream into command Responses and barcode ScanResults.

The scanner shares one serial line for both: replies to our commands start with
``02 00``; anything else is barcode data terminated by CR/LF (or by an idle gap,
see ``flush()``).
"""
import time
from dataclasses import dataclass, field
from typing import List, Union

from .frame import RSP_HEADER, NO_CRC, Response, crc16_ccitt
from ..exceptions import ProtocolError

MAX_BARCODE = 4096


@dataclass(frozen=True)
class ScanResult:
    data: bytes
    timestamp: float = field(default_factory=time.time)

    @property
    def text(self) -> str:
        return self.data.decode("utf-8", errors="replace")


Message = Union[Response, ScanResult]


class StreamParser:
    def __init__(self, terminators: bytes = b"\r\n"):
        self._buf = bytearray()
        self._terms = set(terminators)

    def feed(self, chunk: bytes) -> List[Message]:
        self._buf.extend(chunk)
        out: List[Message] = []
        while self._buf:
            if self._buf[0] in self._terms:          # stray terminators
                del self._buf[0]
                continue
            if self._buf[0] == RSP_HEADER[0]:
                if len(self._buf) < 2:
                    break
                if self._buf[1] == RSP_HEADER[1]:
                    msg = self._take_response()
                    if msg is None:
                        break                       # incomplete frame, wait
                    out.append(msg)
                    continue
            msg = self._take_barcode()
            if msg is None:
                break
            out.append(msg)
        return out

    def flush(self) -> List[Message]:
        """Emit pending non-response bytes as a barcode (call after an idle gap)."""
        if self._buf and not self._buf.startswith(RSP_HEADER):
            data = bytes(self._buf)
            self._buf.clear()
            return [ScanResult(data)]
        return []

    def _take_response(self):
        if len(self._buf) < 4:
            return None
        total = 4 + self._buf[3] + 2
        if len(self._buf) < total:
            return None
        frame = bytes(self._buf[:total])
        del self._buf[:total]
        body, crc = frame[2:-2], frame[-2:]
        if crc != NO_CRC and crc != crc16_ccitt(body).to_bytes(2, "big"):
            raise ProtocolError(f"response CRC mismatch: {frame.hex(' ')}")
        return Response(status=frame[2], data=frame[4:-2])

    def _take_barcode(self):
        for i, b in enumerate(self._buf):
            if b in self._terms:
                data = bytes(self._buf[:i])
                del self._buf[:i + 1]
                return ScanResult(data)
        if len(self._buf) > MAX_BARCODE:
            return self.flush()[0]
        return None
