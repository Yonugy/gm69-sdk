"""gm69d - bridge daemon.

Owns the serial port exclusively, auto-reconnects on USB unplug, broadcasts scan
events to every connected client and serialises configuration commands.

    gm69d --port /dev/ttyACM0 --socket /run/gm69/gm69.sock
    gm69d --simulate                      # no hardware needed
"""
import argparse
import json
import logging
import os
import signal
import socketserver
import threading
import time

from . import DEFAULT_SOCKET
from .rpc import METHODS
from ..exceptions import GM69Error
from ..protocol.parser import ScanResult
from ..scanner import Scanner
from ..transport.serial_transport import SerialTransport
from ..transport.simulator import SimulatedGM69

log = logging.getLogger("gm69d")


def _dump(obj) -> bytes:
    # compact, ASCII-only (binary barcode bytes become \\uXXXX) -> trivial to parse in C
    return (json.dumps(obj, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


class Bridge:
    def __init__(self, scanner: Scanner, socket_path: str, reconnect_interval: float = 2.0):
        self.scanner = scanner
        self.socket_path = socket_path
        self.reconnect_interval = reconnect_interval
        self._clients = set()
        self._clients_lock = threading.Lock()
        self._stop = threading.Event()
        self._server = None
        scanner.on_scan(self._on_scan)
        scanner.on_disconnect(lambda e: self.broadcast({"event": "status", "connected": False}))

    # -- client registry ------------------------------------------------------
    def add_client(self, h):
        with self._clients_lock:
            self._clients.add(h)

    def remove_client(self, h):
        with self._clients_lock:
            self._clients.discard(h)

    def broadcast(self, obj) -> None:
        line = _dump(obj)
        with self._clients_lock:
            clients = list(self._clients)
        for c in clients:
            c.send(line)

    def _on_scan(self, r: ScanResult) -> None:
        self.broadcast({"event": "scan", "data": r.data.decode("latin-1"), "ts": round(r.timestamp, 3)})

    # -- request handling -----------------------------------------------------
    def handle_request(self, req: dict) -> dict:
        rid = req.get("id")
        method = req.get("method")
        fn = METHODS.get(method)
        if fn is None:
            return {"id": rid, "error": {"code": "MethodNotFound", "message": f"unknown method {method!r}"}}
        try:
            return {"id": rid, "result": fn(self.scanner, req.get("params") or {})}
        except GM69Error as e:
            return {"id": rid, "error": {"code": type(e).__name__, "message": str(e)}}
        except (KeyError, ValueError, TypeError) as e:
            return {"id": rid, "error": {"code": "InvalidParams", "message": str(e)}}

    # -- lifecycle ------------------------------------------------------------
    def _supervise(self) -> None:
        while not self._stop.is_set():
            if not self.scanner.is_open:
                try:
                    self.scanner.close()
                    self.scanner.open()
                    log.info("scanner connected")
                    self.broadcast({"event": "status", "connected": True})
                except GM69Error as e:
                    log.debug("reconnect failed: %s", e)
            self._stop.wait(self.reconnect_interval)

    def serve_forever(self) -> None:
        if os.path.exists(self.socket_path):
            os.unlink(self.socket_path)
        os.makedirs(os.path.dirname(self.socket_path) or ".", exist_ok=True)
        bridge = self

        class Handler(socketserver.StreamRequestHandler):
            def setup(self):
                super().setup()
                self._wlock = threading.Lock()
                bridge.add_client(self)

            def send(self, line: bytes):
                try:
                    with self._wlock:
                        self.wfile.write(line)
                        self.wfile.flush()
                except OSError:
                    bridge.remove_client(self)

            def handle(self):
                for raw in self.rfile:
                    try:
                        req = json.loads(raw)
                    except ValueError:
                        self.send(_dump({"id": None, "error": {"code": "ParseError", "message": "bad JSON"}}))
                        continue
                    self.send(_dump(bridge.handle_request(req)))

            def finish(self):
                bridge.remove_client(self)
                super().finish()

        class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
            daemon_threads = True

        self._server = Server(self.socket_path, Handler)
        os.chmod(self.socket_path, 0o660)  # restrict to owner + group (e.g. "gm69")
        threading.Thread(target=self._supervise, name="gm69-supervisor", daemon=True).start()
        log.info("listening on %s", self.socket_path)
        try:
            self._server.serve_forever()
        finally:
            self._server.server_close()
            if os.path.exists(self.socket_path):
                os.unlink(self.socket_path)

    def shutdown(self) -> None:
        self._stop.set()
        self.scanner.close()
        if self._server:
            threading.Thread(target=self._server.shutdown, daemon=True).start()


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="gm69d", description="GM69 scanner bridge daemon")
    ap.add_argument("--port", default=os.environ.get("GM69_PORT", "/dev/ttyACM0"))
    ap.add_argument("--baudrate", type=int, default=9600)
    ap.add_argument("--socket", default=os.environ.get("GM69_SOCKET", DEFAULT_SOCKET))
    ap.add_argument("--simulate", action="store_true", help="use the built-in GM69 simulator")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")

    transport = SimulatedGM69() if a.simulate else SerialTransport(a.port, a.baudrate)
    bridge = Bridge(Scanner(transport=transport), a.socket)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: bridge.shutdown())
    bridge.serve_forever()


if __name__ == "__main__":
    main()
