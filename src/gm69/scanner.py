"""High-level, developer-facing API.

    from gm69 import Scanner, ScanMode

    with Scanner("/dev/ttyACM0") as s:
        s.set_scan_mode(ScanMode.COMMAND)
        s.set_buzzer(False)
        s.save_settings()
        s.on_scan(lambda r: print(r.text))
        s.trigger_scan()
"""
import logging
import queue
import threading
from typing import Callable, List, Optional

from .enums import AimingMode, LightingMode, ScanMode
from .exceptions import CommandError, ConnectionError, GM69Error, TimeoutError
from .protocol import registers as R
from .protocol.frame import Command, Response
from .protocol.parser import ScanResult, StreamParser
from .transport.base import Transport
from .transport.serial_transport import SerialTransport

log = logging.getLogger(__name__)

ScanCallback = Callable[[ScanResult], None]


class Scanner:
    def __init__(
        self,
        port: Optional[str] = None,
        *,
        baudrate: int = 9600,
        transport: Optional[Transport] = None,
        timeout: float = 1.0,
        use_crc: bool = True,
        idle_flush: float = 0.1,
    ):
        if transport is None:
            if port is None:
                raise ValueError("give either port or transport")
            transport = SerialTransport(port, baudrate)
        self._t = transport
        self.timeout = timeout
        self.use_crc = use_crc
        self._idle_flush = idle_flush
        self._parser = StreamParser()
        self._responses: "queue.Queue[Response]" = queue.Queue()
        self._scans: "queue.Queue[ScanResult]" = queue.Queue(maxsize=256)
        self._scan_cbs: List[ScanCallback] = []
        self._disconnect_cbs: List[Callable[[Exception], None]] = []
        self._cmd_lock = threading.Lock()
        self._reader: Optional[threading.Thread] = None
        self._running = False

    # ------------------------------------------------------------------ lifecycle
    def open(self) -> "Scanner":
        self._t.open()
        self._running = True
        self._reader = threading.Thread(target=self._read_loop, name="gm69-reader", daemon=True)
        self._reader.start()
        return self

    def close(self) -> None:
        self._running = False
        self._t.close()
        if self._reader and self._reader is not threading.current_thread():
            self._reader.join(timeout=1.0)
        self._reader = None

    @property
    def is_open(self) -> bool:
        return self._running and self._t.is_open

    def __enter__(self) -> "Scanner":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------ events
    def on_scan(self, callback: ScanCallback) -> Callable[[], None]:
        """Register a callback (runs on the reader thread). Returns an unsubscribe fn."""
        self._scan_cbs.append(callback)
        return lambda: self._scan_cbs.remove(callback)

    def on_disconnect(self, callback: Callable[[Exception], None]) -> None:
        self._disconnect_cbs.append(callback)

    def read_barcode(self, timeout: Optional[float] = None) -> Optional[ScanResult]:
        """Block until a barcode arrives (or timeout -> None)."""
        try:
            return self._scans.get(timeout=timeout)
        except queue.Empty:
            return None

    # ------------------------------------------------------------------ low-level
    def read_register(self, address: int, count: int = 1) -> bytes:
        return self._transact(Command.read(address, count)).data

    def write_register(self, address: int, data: bytes) -> None:
        self._transact(Command.write(address, data))

    def update_bits(self, address: int, mask: int, value: int) -> None:
        """Read-modify-write a single register byte."""
        cur = self.read_register(address)[0]
        new = (cur & ~mask & 0xFF) | (value & mask)
        if new != cur:
            self.write_register(address, bytes([new]))

    def save_settings(self) -> None:
        """Persist current settings to the scanner's flash (survives power cycle)."""
        self._transact(Command.save())

    # ------------------------------------------------------------------ high-level
    def set_scan_mode(self, mode: ScanMode) -> None:
        self._set_field(R.FLAG_MODE_SHIFT, 0b11, int(ScanMode(mode)))

    def get_scan_mode(self) -> ScanMode:
        return ScanMode(self._get_field(R.FLAG_MODE_SHIFT, 0b11))

    def set_lighting(self, mode: LightingMode) -> None:
        self._set_field(R.FLAG_LIGHTING_SHIFT, 0b11, int(LightingMode(mode)))

    def get_lighting(self) -> LightingMode:
        return LightingMode(self._get_field(R.FLAG_LIGHTING_SHIFT, 0b11))

    def set_aiming(self, mode: AimingMode) -> None:
        self._set_field(R.FLAG_AIMING_SHIFT, 0b11, int(AimingMode(mode)))

    def get_aiming(self) -> AimingMode:
        return AimingMode(self._get_field(R.FLAG_AIMING_SHIFT, 0b11))

    def set_buzzer(self, enabled: bool) -> None:
        self._set_field(R.FLAG_BUZZER_BIT, 1, int(bool(enabled)))

    def get_buzzer(self) -> bool:
        return bool(self._get_field(R.FLAG_BUZZER_BIT, 1))

    def set_led(self, enabled: bool) -> None:
        self._set_field(R.FLAG_LED_BIT, 1, int(bool(enabled)))

    def get_led(self) -> bool:
        return bool(self._get_field(R.FLAG_LED_BIT, 1))

    def set_read_timeout(self, seconds: float) -> None:
        """Single-read timeout, 0.1 s resolution, 0 = unlimited (max 25.5 s)."""
        units = round(seconds * 10)
        if not 0 <= units <= 0xFF:
            raise ValueError("timeout must be 0..25.5 s")
        self.write_register(R.REG_READ_TIME, bytes([units]))

    def get_read_timeout(self) -> float:
        return self.read_register(R.REG_READ_TIME)[0] / 10.0

    def trigger_scan(self) -> None:
        """Start one read. Scanner must be in ScanMode.COMMAND."""
        self.write_register(R.REG_TRIGGER, bytes([R.TRIGGER_START]))

    def factory_reset(self) -> None:
        self.write_register(R.REG_RESTORE, bytes([R.RESTORE_FACTORY]))

    def get_settings(self) -> dict:
        """Snapshot of common settings as a plain dict."""
        flags = self.read_register(R.REG_FLAGS)[0]
        f = lambda shift, mask: (flags >> shift) & mask  # noqa: E731
        return {
            "scan_mode": ScanMode(f(R.FLAG_MODE_SHIFT, 3)).name.lower(),
            "lighting": LightingMode(f(R.FLAG_LIGHTING_SHIFT, 3)).name.lower(),
            "aiming": AimingMode(f(R.FLAG_AIMING_SHIFT, 3)).name.lower(),
            "buzzer": bool(f(R.FLAG_BUZZER_BIT, 1)),
            "led": bool(f(R.FLAG_LED_BIT, 1)),
            "read_timeout": self.get_read_timeout(),
        }

    # ------------------------------------------------------------------ internals
    def _set_field(self, shift: int, mask: int, value: int) -> None:
        self.update_bits(R.REG_FLAGS, mask << shift, value << shift)

    def _get_field(self, shift: int, mask: int) -> int:
        return (self.read_register(R.REG_FLAGS)[0] >> shift) & mask

    def _transact(self, cmd: Command) -> Response:
        if not self.is_open:
            raise ConnectionError("scanner not open")
        with self._cmd_lock:  # one command in flight at a time
            while not self._responses.empty():
                self._responses.get_nowait()
            frame = cmd.encode(self.use_crc)
            log.debug("TX %s", frame.hex(" "))
            self._t.write(frame)
            try:
                rsp = self._responses.get(timeout=self.timeout)
            except queue.Empty:
                raise TimeoutError(f"no response to {cmd.type.name} 0x{cmd.address:04X}") from None
        if not rsp.ok:
            raise CommandError(f"scanner rejected {cmd.type.name} 0x{cmd.address:04X} (status {rsp.status})")
        return rsp

    def _read_loop(self) -> None:
        idle = 0.0
        while self._running:
            try:
                chunk = self._t.read(256, 0.05)
            except ConnectionError as e:
                if self._running:
                    log.warning("scanner disconnected: %s", e)
                    self._running = False
                    for cb in list(self._disconnect_cbs):
                        cb(e)
                return
            try:
                if chunk:
                    log.debug("RX %s", chunk.hex(" "))
                    idle = 0.0
                    msgs = self._parser.feed(chunk)
                else:
                    idle += 0.05
                    msgs = self._parser.flush() if idle >= self._idle_flush else []
            except GM69Error as e:
                log.warning("dropping bad data: %s", e)
                continue
            for m in msgs:
                log.debug("parsed %r", m)
                if isinstance(m, Response):
                    self._responses.put(m)
                else:
                    self._dispatch_scan(m)

    def _dispatch_scan(self, result: ScanResult) -> None:
        if self._scans.full():
            self._scans.get_nowait()  # drop oldest
        self._scans.put_nowait(result)
        for cb in list(self._scan_cbs):
            try:
                cb(result)
            except Exception:  # never let user code kill the reader thread
                log.exception("scan callback failed")
