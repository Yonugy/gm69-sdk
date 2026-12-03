"""In-memory GM69 that speaks SSI. Use it for tests, CI and app development
without hardware:

    sim = SimulatedGM69()
    with Scanner(transport=sim) as s:
        sim.scan("4006381333931")      # pretend a barcode was read
"""
import threading
from typing import Dict

from .base import Transport
from ..exceptions import ConnectionError
from ..protocol import params as P
from ..protocol import ssi
from ..protocol.ssi import Opcode, Param

FACTORY_DEFAULTS: Dict[Param, int] = {
    P.READ_MODE: 0x04, P.DUPLICATE_FILTER: 0x00, P.DUPLICATE_FILTER_HALF_S: 0x05,
    P.SCAN_TIMEOUT: 0x03, P.PAUSE_BETWEEN_READS: 0x05, P.SENSITIVITY: 0x02, P.AUTOSENSE_WAIT: 0x05,
    P.CODES_1D: 1, P.CODES_QR: 1, P.CODES_DATAMATRIX: 1, P.CODES_PDF417: 1,
    P.ILLUMINATION: 0x00, P.AIMING: 0x00, P.AIMER_BLINK: 0x01, P.GOOD_READ_LED: 1,
    P.VOLUME: 0x00, P.GOOD_READ_BEEP: 1, P.POWER_ON_BEEP: 1, P.MUTE: 0,
    P.BAUD_RATE: 0x06, P.SETUP_BARCODES: 1, P.TERMINATOR: 0x01,
}


class SimulatedGM69(Transport):
    def __init__(self, sim_barcode: bytes = b"SIM-0001"):
        self.params: Dict[Param, int] = dict(FACTORY_DEFAULTS)
        self.sim_barcode = sim_barcode   # sent after start_decode() in host mode
        self.silent = False              # True: ignore all commands (a scanner that never answers)
        self.ack_params = True           # False: apply PARAM_SEND without an ACK
        self.received = []               # every frame received from the host
        self.baudrate = 9600
        self._in = bytearray()
        self._rx = bytearray()
        self._cv = threading.Condition()
        self._open = False

    # ---------------------------------------------------------------- Transport
    def open(self) -> None:
        self._open = True

    def close(self) -> None:
        with self._cv:
            self._open = False
            self._cv.notify_all()

    @property
    def is_open(self) -> bool:
        return self._open

    def set_baudrate(self, baudrate: int) -> None:
        self.baudrate = baudrate

    def read(self, max_bytes: int, timeout: float) -> bytes:
        with self._cv:
            if not self._rx and self._open:
                self._cv.wait(timeout)
            if not self._open:
                raise ConnectionError("simulator closed")
            out = bytes(self._rx[:max_bytes])
            del self._rx[:max_bytes]
            return out

    def write(self, data: bytes) -> None:
        if not self._open:
            raise ConnectionError("simulator closed")
        self._in.extend(data)
        while self._in:
            if self._in[0] == 0x00:          # wake byte
                del self._in[0]
                continue
            need = self._in[0] + 2
            if len(self._in) < need:
                return
            raw = bytes(self._in[:need])
            del self._in[:need]
            self.received.append(raw)
            if not self.silent:
                self._handle(ssi.decode_frame(raw))

    # ---------------------------------------------------------------- test helpers
    def inject(self, raw: bytes) -> None:
        """Push raw bytes as if the scanner sent them."""
        with self._cv:
            self._rx.extend(raw)
            self._cv.notify_all()

    def scan(self, text: str) -> None:
        """Pretend a barcode was read."""
        self.inject(text.encode() + b"\r\n")

    # ---------------------------------------------------------------- scanner behaviour
    def _reply(self, opcode: int, payload: bytes = b"") -> None:
        self.inject(ssi.build_frame(opcode, payload, source=ssi.SOURCE_SCANNER))

    def _handle(self, f: ssi.Frame) -> None:
        if f.opcode == Opcode.PARAM_SEND:
            for param, value in f.param_values():
                if param == P.FACTORY_RESET:
                    self.params = dict(FACTORY_DEFAULTS)
                else:
                    self.params[param] = value
            if self.ack_params:
                self._reply(Opcode.CMD_ACK)
        elif f.opcode == Opcode.PARAM_REQUEST:
            payload, k = bytearray([0x00]), 0
            while k < len(f.payload):
                prefix = 0
                if f.payload[k] in ssi.PREFIXES:
                    prefix, k = f.payload[k], k + 1
                param = Param(f.payload[k], prefix)
                k += 1
                if param in self.params:
                    payload += param.encode() + bytes([self.params[param]])
            self._reply(Opcode.PARAM_SEND, bytes(payload))
        elif f.opcode in (Opcode.START_DECODE, Opcode.STOP_DECODE):
            self._reply(Opcode.CMD_ACK)
            if f.opcode == Opcode.START_DECODE and self.params[P.READ_MODE] == 0x08:
                threading.Timer(0.3, lambda: self.inject(self.sim_barcode + b"\r\n")).start()
        # CMD_ACK from the host needs no answer
