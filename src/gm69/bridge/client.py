"""RemoteScanner: same API as Scanner, but talks to gm69d over the Unix socket.

Use this when gm69d is running (it owns the port, so a direct Scanner would fail).
"""
import itertools
import json
import queue
import socket
import threading
from typing import Callable, List, Optional

from . import DEFAULT_SOCKET
from .rpc import METHODS
from .. import exceptions as exc
from ..enums import AimingMode, LightingMode, ScanMode
from ..protocol.parser import ScanResult

_ERRORS = {"TimeoutError": exc.TimeoutError, "CommandError": exc.CommandError,
           "ConnectionError": exc.ConnectionError, "ProtocolError": exc.ProtocolError}

# positional-arg name for each method so RemoteScanner.set_buzzer(True) works like Scanner
_ARG_NAMES = {
    "set_scan_mode": ("mode",), "set_lighting": ("mode",), "set_aiming": ("mode",),
    "set_buzzer": ("enabled",), "set_led": ("enabled",), "set_read_timeout": ("seconds",),
    "read_register": ("address", "count"), "write_register": ("address", "data"),
}

# convert JSON results back to the same types Scanner returns
_RESULT_TYPES = {
    "get_scan_mode": lambda v: ScanMode[v.upper()],
    "get_lighting": lambda v: LightingMode[v.upper()],
    "get_aiming": lambda v: AimingMode[v.upper()],
    "read_register": bytes.fromhex,
}


class RemoteScanner:
    def __init__(self, socket_path: str = DEFAULT_SOCKET, timeout: float = 3.0):
        self.socket_path = socket_path
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None
        self._ids = itertools.count(1)
        self._pending = {}
        self._pending_lock = threading.Lock()
        self._wlock = threading.Lock()
        self._scan_cbs: List[Callable[[ScanResult], None]] = []
        self._scans: "queue.Queue[ScanResult]" = queue.Queue(maxsize=256)

    def open(self) -> "RemoteScanner":
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(self.socket_path)
        except OSError as e:
            raise exc.ConnectionError(f"cannot connect to gm69d at {self.socket_path}: {e}") from e
        self._sock = s
        threading.Thread(target=self._read_loop, name="gm69-remote", daemon=True).start()
        return self

    def close(self) -> None:
        if self._sock:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._sock.close()
            self._sock = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *a):
        self.close()

    def on_scan(self, cb):
        self._scan_cbs.append(cb)
        return lambda: self._scan_cbs.remove(cb)

    def read_barcode(self, timeout: Optional[float] = None) -> Optional[ScanResult]:
        try:
            return self._scans.get(timeout=timeout)
        except queue.Empty:
            return None

    def call(self, method: str, **params):
        if self._sock is None:
            raise exc.ConnectionError("not connected")
        rid = next(self._ids)
        slot: "queue.Queue[dict]" = queue.Queue(1)
        with self._pending_lock:
            self._pending[rid] = slot
        try:
            line = json.dumps({"id": rid, "method": method, "params": params}) + "\n"
            with self._wlock:
                self._sock.sendall(line.encode())
            try:
                rsp = slot.get(timeout=self.timeout)
            except queue.Empty:
                raise exc.TimeoutError(f"gm69d did not answer {method}") from None
        finally:
            with self._pending_lock:
                self._pending.pop(rid, None)
        if "error" in rsp:
            e = rsp["error"]
            raise _ERRORS.get(e.get("code"), exc.GM69Error)(e.get("message"))
        return rsp.get("result")

    def __getattr__(self, name):
        if name not in METHODS:
            raise AttributeError(name)
        names = _ARG_NAMES.get(name, ())

        def method(*args, **kwargs):
            params = dict(zip(names, args), **kwargs)
            for k, v in params.items():
                if hasattr(v, "name") and hasattr(v, "value"):  # Enum -> "continuous"
                    params[k] = v.name.lower()
                elif isinstance(v, (bytes, bytearray)):
                    params[k] = bytes(v).hex()
            result = self.call(name, **params)
            conv = _RESULT_TYPES.get(name)
            return conv(result) if conv else result

        return method

    def _read_loop(self):
        f = self._sock.makefile("rb")
        try:
            for raw in f:
                msg = json.loads(raw)
                if "event" in msg:
                    if msg["event"] == "scan":
                        r = ScanResult(msg["data"].encode("latin-1"), msg.get("ts", 0.0))
                        if self._scans.full():
                            self._scans.get_nowait()
                        self._scans.put_nowait(r)
                        for cb in list(self._scan_cbs):
                            cb(r)
                    continue
                with self._pending_lock:
                    slot = self._pending.get(msg.get("id"))
                if slot:
                    slot.put(msg)
        except (OSError, ValueError):
            pass
