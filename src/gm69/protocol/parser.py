"""Splits the raw serial byte stream into SSI messages and barcodes.

The scanner shares one serial line for both: barcodes are plain bytes ending in
CR/LF; SSI messages (ACK, NAK, setting values) are binary frames. A frame is only
looked for at the start of a message, never in the middle of a barcode.
"""
import time
from dataclasses import dataclass, field
from typing import List, Union

from . import ssi
from ..exceptions import ProtocolError

MAX_BARCODE = 4096


@dataclass(frozen=True)
class ScanResult:
    data: bytes
    timestamp: float = field(default_factory=time.time)

    @property
    def text(self) -> str:
        return self.data.decode("utf-8", errors="replace")


Message = Union[ssi.Frame, ScanResult]


class StreamParser:
    def __init__(self, terminators: bytes = b"\r\n"):
        self._buf = bytearray()
        self._terms = set(terminators)

    def feed(self, chunk: bytes) -> List[Message]:
        self._buf.extend(chunk)
        out: List[Message] = []
        while self._buf:
            if self._buf[0] in self._terms:            # stray CR/LF between messages
                del self._buf[0]
                continue
            frame = self._try_frame()
            if frame == "wait":
                break
            if frame is not None:
                out.append(frame)
                continue
            barcode = self._take_barcode()
            if barcode is None:
                break
            out.append(barcode)
        return out

    def flush(self) -> List[Message]:
        """Emit whatever is pending as a barcode (call after an idle gap)."""
        if not self._buf:
            return []
        data = bytes(self._buf)
        self._buf.clear()
        return [ScanResult(data)]

    def _try_frame(self):
        """Return a Frame, None (not a frame) or "wait" (maybe a frame, need more bytes)."""
        buf = self._buf
        if len(buf) < 2:
            return "wait" if 0x04 <= buf[0] <= 0x50 else None
        if not ssi.could_start_frame(buf[0], buf[1]):
            return None
        need = buf[0] + 2
        if len(buf) < need:
            return "wait"
        try:
            frame = ssi.decode_frame(bytes(buf[:need]))
        except ProtocolError:
            return None                                 # bad checksum: treat as data
        del buf[:need]
        return frame

    def _take_barcode(self):
        for i, b in enumerate(self._buf):
            if b in self._terms:
                data = bytes(self._buf[:i])
                del self._buf[:i + 1]
                return ScanResult(data)
        if len(self._buf) > MAX_BARCODE:
            return self.flush()[0]
        return None
