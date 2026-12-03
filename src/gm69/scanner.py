"""High-level, developer-facing API for the GM69 (Zebra SSI protocol).

    from gm69 import Scanner, ReadMode

    with Scanner("COM3") as s:
        s.set_read_mode(ReadMode.CONTINUOUS)
        print(s.read_settings())
        s.on_scan(lambda r: print(r.text))

Every set_xxx() change is permanent: the scanner keeps it after power-off.
"""
import logging
import queue
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional

from .enums import (BaudRate, DuplicateFilter, LightMode, ReadMode, Sensitivity,
                    Symbology, Volume)
from .exceptions import CommandError, ConnectionError, GM69Error, TimeoutError
from .protocol import params as P
from .protocol import ssi
from .protocol.parser import ScanResult, StreamParser
from .protocol.ssi import Frame, Opcode, Param
from .settings import SETTINGS, SETTINGS_BY_NAME, ScannerSettings
from .transport.base import Transport
from .transport.serial_transport import SerialTransport

log = logging.getLogger(__name__)

ScanCallback = Callable[[ScanResult], None]
MAX_REQUEST_BYTES = 19    # parameter bytes per PARAM_REQUEST (same split as the YonuKiosk C app)
WAKE_DELAY = 0.05         # seconds to wait after the wake byte


def _chunks(params: List[Param], max_bytes: int) -> List[List[Param]]:
    """Split params into groups whose encoded size fits in one request."""
    groups, current, size = [], [], 0
    for p in params:
        n = len(p.encode())
        if current and size + n > max_bytes:
            groups.append(current)
            current, size = [], 0
        current.append(p)
        size += n
    if current:
        groups.append(current)
    return groups


class Scanner:
    def __init__(
        self,
        port: Optional[str] = None,
        *,
        baudrate: int = 9600,
        transport: Optional[Transport] = None,
        timeout: float = 1.0,
        idle_flush: float = 0.1,
    ):
        if transport is None:
            if port is None:
                raise ValueError("give either port or transport")
            transport = SerialTransport(port, baudrate)
        self._t = transport
        self.timeout = timeout
        self._idle_flush = idle_flush
        self._parser = StreamParser()
        self._frames: "queue.Queue[Frame]" = queue.Queue()
        self._scans: "queue.Queue[ScanResult]" = queue.Queue(maxsize=256)
        self._scan_cbs: List[ScanCallback] = []
        self._disconnect_cbs: List[Callable[[Exception], None]] = []
        self._cmd_lock = threading.Lock()
        self._reader: Optional[threading.Thread] = None
        self._running = False
        self.last_activity = 0.0  # time.monotonic() of the last byte received

    # ================================================================ lifecycle
    def open(self) -> "Scanner":
        self._t.open()
        self._parser = StreamParser()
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

    # ================================================================ barcodes
    def on_scan(self, callback: ScanCallback) -> Callable[[], None]:
        """Call ``callback(ScanResult)`` for every barcode (on the reader thread).
        Returns a function that unregisters it."""
        self._scan_cbs.append(callback)
        return lambda: self._scan_cbs.remove(callback)

    def on_disconnect(self, callback: Callable[[Exception], None]) -> None:
        self._disconnect_cbs.append(callback)

    def read_barcode(self, timeout: Optional[float] = None) -> Optional[ScanResult]:
        """Wait for the next barcode. Returns None if ``timeout`` seconds pass."""
        try:
            return self._scans.get(timeout=timeout)
        except queue.Empty:
            return None

    # ================================================================ reading settings
    def read_settings(self, timeout: Optional[float] = None) -> ScannerSettings:
        """Ask the scanner for its current settings.

        Settings the scanner doesn't report stay ``None``.
        Raises TimeoutError if the scanner reports nothing at all."""
        wanted = [p for s in SETTINGS for p in s.params]
        values = self.request_params(wanted, timeout)
        if not values:
            raise TimeoutError("scanner did not report its settings")
        result = ScannerSettings()
        for param, byte in values.items():
            for setting in SETTINGS:
                if param in setting.params:
                    decoded = setting.decode(param, byte)
                    if decoded is not None:
                        setattr(result, setting.name, decoded)
        return result

    def ping(self, timeout: float = 1.0) -> bool:
        """True if the scanner answers a small request (its read mode)."""
        try:
            return bool(self.request_params([P.READ_MODE], timeout))
        except GM69Error:
            return False

    # ================================================================ changing settings
    def apply(self, name: str, value) -> bool:
        """Change one setting by its ScannerSettings field name, e.g.
        ``apply("volume", Volume.LOW)``. See send_param() for the return value."""
        try:
            setting = SETTINGS_BY_NAME[name]
        except KeyError:
            raise ValueError(f"unknown setting {name!r}") from None
        param, byte = setting.encode(value)
        return self.send_param(param, byte)

    def apply_settings(self, settings: ScannerSettings) -> Dict[str, bool]:
        """Send every known value in ``settings``. Returns {name: confirmed}."""
        return {name: self.apply(name, value) for name, value in settings.known().items()
                if name != "baud_rate"}

    # Scan
    def set_read_mode(self, mode: ReadMode) -> bool:
        return self.apply("read_mode", mode)

    def set_duplicate_filter(self, value: DuplicateFilter) -> bool:
        return self.apply("duplicate_filter", value)

    def set_scan_timeout(self, seconds: int) -> bool:
        """3, 5, 10 or 20 seconds, or 0 for never."""
        return self.apply("scan_timeout", seconds)

    def set_pause_between_reads(self, seconds: float) -> bool:
        """Continuous mode: pause between reads, 0 - 25.5 s in 0.1 s steps."""
        return self.apply("pause_between_reads", seconds)

    def set_sensitivity(self, value: Sensitivity) -> bool:
        return self.apply("sensitivity", value)

    def set_autosense_wait(self, seconds: float) -> bool:
        """Auto-sense mode: how long the code must be still before reading (0.3, 0.5 or 1 s)."""
        return self.apply("autosense_wait", seconds)

    def set_symbology(self, symbology: Symbology, enabled: bool) -> bool:
        return self.apply(symbology.value, bool(enabled))

    # Lights
    def set_illumination(self, mode: LightMode) -> bool:
        return self.apply("illumination", mode)

    def set_aiming(self, mode: LightMode) -> bool:
        return self.apply("aiming", mode)

    def set_aimer_blink(self, enabled: bool) -> bool:
        return self.apply("aimer_blink", bool(enabled))

    def set_good_read_led(self, enabled: bool) -> bool:
        return self.apply("good_read_led", bool(enabled))

    # Sound
    def set_volume(self, volume: Volume) -> bool:
        return self.apply("volume", volume)

    def set_good_read_beep(self, enabled: bool) -> bool:
        return self.apply("good_read_beep", bool(enabled))

    def set_power_on_beep(self, enabled: bool) -> bool:
        return self.apply("power_on_beep", bool(enabled))

    def set_mute(self, muted: bool) -> bool:
        """Silent mode: all scanner sounds off. Other sound settings are kept."""
        return self.apply("mute", bool(muted))

    # System
    def set_setup_barcodes(self, enabled: bool) -> bool:
        """Whether the scanner reacts to setup barcodes from the manual."""
        return self.apply("setup_barcodes", bool(enabled))

    def set_baud_rate(self, baud: BaudRate) -> bool:
        """Change the scanner's baud rate, then switch this side to match."""
        confirmed = self.apply("baud_rate", baud)
        time.sleep(0.1)                    # let the scanner switch first
        self._t.set_baudrate(baud.value)
        return confirmed

    def factory_reset(self) -> bool:
        """Restore factory settings, then turn the CR LF terminator back on
        (the SDK needs it to tell barcodes apart)."""
        confirmed = self.send_param(P.FACTORY_RESET, P.FACTORY_RESET_VALUE)
        time.sleep(0.5)
        self.send_param(P.TERMINATOR, P.TERMINATOR_CR_LF)
        return confirmed

    # Host mode ("touch screen" reading)
    def start_decode(self) -> bool:
        """Start reading. Only works in ReadMode.HOST. Stops by itself after a
        successful read or when the scan timeout runs out."""
        return self._command(ssi.start_decode(), wake=True)

    def stop_decode(self) -> bool:
        return self._command(ssi.stop_decode(), wake=True)

    # ================================================================ low level
    def send_param(self, param: Param, value: int, permanent: bool = True) -> bool:
        """Send one PARAM_SEND.

        Returns True if the scanner acknowledged it, False if it didn't answer
        within ``timeout`` (the change was sent but not confirmed).
        Raises CommandError if the scanner rejected it (NAK)."""
        log.debug("set %r = 0x%02X", param, value)
        return self._command(ssi.param_send(param, value, permanent))

    def request_params(self, params: Iterable[Param], timeout: Optional[float] = None) -> Dict[Param, int]:
        """Ask for the current value of each parameter. Returns {Param: byte}
        for the ones the scanner reported (may be fewer than asked for)."""
        params = list(params)
        timeout = self.timeout if timeout is None else timeout
        values: Dict[Param, int] = {}
        with self._cmd_lock:
            self._wake()
            for chunk in _chunks(params, MAX_REQUEST_BYTES):
                self._write(ssi.param_request(chunk))
                self._collect_values(set(chunk), values, timeout)
        return values

    # ================================================================ internals
    def _command(self, frame: bytes, wake: bool = False) -> bool:
        with self._cmd_lock:
            if wake:
                self._wake()
            self._write(frame)
            deadline = time.monotonic() + self.timeout
            while True:
                reply = self._next_frame(deadline)
                if reply is None:
                    log.debug("no ACK for %s", frame.hex(" "))
                    return False
                if reply.is_ack:
                    return True
                if reply.is_nak:
                    raise CommandError(f"scanner rejected {frame.hex(' ')}")

    def _collect_values(self, wanted: set, values: Dict[Param, int], timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while wanted - set(values):
            reply = self._next_frame(deadline)
            if reply is None:
                return
            if reply.opcode == Opcode.PARAM_SEND and reply.source == ssi.SOURCE_SCANNER:
                self._t.write(ssi.ack())          # SSI: acknowledge the scanner's message
                values.update(reply.param_values())
                deadline = time.monotonic() + min(timeout, 0.3)  # more frames follow quickly
            elif reply.is_nak:
                return

    def _wake(self) -> None:
        self._write(ssi.WAKE_BYTE)
        time.sleep(WAKE_DELAY)

    def _write(self, data: bytes) -> None:
        if not self.is_open:
            raise ConnectionError("scanner not open")
        if data != ssi.WAKE_BYTE:
            log.debug("TX %s", data.hex(" "))
            self._drain_frames()
        self._t.write(data)

    def _drain_frames(self) -> None:
        while not self._frames.empty():
            self._frames.get_nowait()

    def _next_frame(self, deadline: float) -> Optional[Frame]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        try:
            return self._frames.get(timeout=remaining)
        except queue.Empty:
            return None

    def _read_loop(self) -> None:
        idle = 0.0
        while self._running:
            try:
                chunk = self._t.read(256, 0.02)
            except ConnectionError as e:
                if self._running:
                    log.warning("scanner disconnected: %s", e)
                    self._running = False
                    for cb in list(self._disconnect_cbs):
                        cb(e)
                return
            if chunk:
                log.debug("RX %s", chunk.hex(" "))
                self.last_activity = time.monotonic()
                idle = 0.0
                msgs = self._parser.feed(chunk)
            else:
                idle += 0.02
                msgs = self._parser.flush() if idle >= self._idle_flush else []
            for m in msgs:
                if isinstance(m, Frame):
                    self._frames.put(m)
                elif m.data:
                    self._dispatch_scan(m)

    def _dispatch_scan(self, result: ScanResult) -> None:
        if self._scans.full():
            self._scans.get_nowait()
        self._scans.put_nowait(result)
        for cb in list(self._scan_cbs):
            try:
                cb(result)
            except Exception:  # user code must never stop the reader
                log.exception("scan callback failed")
