"""In-memory GM69 emulator. Use for unit tests, CI and UI development without hardware."""
import threading
from collections import defaultdict

from .base import Transport
from ..exceptions import ConnectionError
from ..protocol.frame import Command, CmdType, Response
from ..protocol import registers as R


class SimulatedGM69(Transport):
    def __init__(self, sim_barcode: bytes = b"SIM-0001"):
        self.registers = defaultdict(int)
        self.registers[R.REG_FLAGS] = 0b1100_0000  # LED on, buzzer on, normal, manual
        self.saved = {}
        self.sim_barcode = sim_barcode
        self.written = []           # every frame written, for assertions
        self._rx = bytearray()
        self._cv = threading.Condition()
        self._open = False

    def open(self) -> None:
        self._open = True

    def close(self) -> None:
        with self._cv:
            self._open = False
            self._cv.notify_all()

    @property
    def is_open(self) -> bool:
        return self._open

    def inject(self, raw: bytes) -> None:
        """Push raw bytes as if the scanner sent them (e.g. b"12345\\r\\n")."""
        with self._cv:
            self._rx.extend(raw)
            self._cv.notify_all()

    def write(self, data: bytes) -> None:
        if not self._open:
            raise ConnectionError("simulator closed")
        self.written.append(bytes(data))
        cmd = Command.decode(data)
        if cmd.type == CmdType.READ:
            count = cmd.data[0]
            payload = bytes(self.registers[cmd.address + i] & 0xFF for i in range(count))
            self.inject(Response(0, payload).encode())
        elif cmd.type == CmdType.WRITE:
            for i, b in enumerate(cmd.data):
                self.registers[cmd.address + i] = b
            self.inject(Response(0, b"\x00").encode())
            if cmd.address == R.REG_TRIGGER and cmd.data[0] & R.TRIGGER_START:
                self.inject(self.sim_barcode + b"\r\n")
        elif cmd.type == CmdType.SAVE:
            self.saved = dict(self.registers)
            self.inject(Response(0, b"\x00").encode())

    def read(self, max_bytes: int, timeout: float) -> bytes:
        with self._cv:
            if not self._rx and self._open:
                self._cv.wait(timeout)
            if not self._open:
                raise ConnectionError("simulator closed")
            out = bytes(self._rx[:max_bytes])
            del self._rx[:max_bytes]
            return out
