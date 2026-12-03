"""Runs the scanner on a background thread so the UI never waits on the serial port.

The UI talks to it with submit()/the helper methods, and reads results from
``events`` (a queue) on its own thread:

    ("scan",   ScanResult)
    ("status", Status)
    ("done",   callback, result, error)    # run callback(result, error) on the UI thread
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from gm69 import GM69Error, Scanner, ScannerSettings
from gm69.transport import SerialTransport, SimulatedGM69

log = logging.getLogger("kiosk.service")

RECONNECT_EVERY = 2.0   # seconds between attempts to reopen the port
CHECK_AFTER_IDLE = 5.0  # ping the scanner after this many quiet seconds

Done = Callable[[object, Optional[Exception]], None]


@dataclass(frozen=True)
class Status:
    state: str          # "connecting" | "ready" | "no_response" | "disconnected"
    detail: str = ""


class ScannerService:
    def __init__(self, port: str, baudrate: int = 9600, simulate: bool = False):
        self.port = port
        self.baudrate = baudrate
        self.simulator = SimulatedGM69() if simulate else None
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.status = Status("connecting")
        self._jobs: "queue.Queue[tuple]" = queue.Queue()
        self._scanner: Optional[Scanner] = None
        self._running = False
        self._last_check = 0.0

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> None:
        self._running = True
        threading.Thread(target=self._run, name="scanner-service", daemon=True).start()

    def stop(self) -> None:
        self._running = False
        if self._scanner:
            self._scanner.close()

    @property
    def port_label(self) -> str:
        return "simulator" if self.simulator else self.port

    # ---------------------------------------------------------------- requests
    def submit(self, job: Callable[[Scanner], object], done: Optional[Done] = None) -> None:
        """Run ``job(scanner)`` on the worker; ``done(result, error)`` runs on the UI thread."""
        self._jobs.put((job, done))

    def apply(self, name: str, value, done: Optional[Done] = None) -> None:
        self.submit(lambda s: s.apply(name, value), done)

    def read_settings(self, done: Optional[Done] = None) -> None:
        self.submit(lambda s: s.read_settings(), done)

    def recheck(self, done: Optional[Done] = None) -> None:
        self.submit(self._check, done)

    # ---------------------------------------------------------------- worker
    def _run(self) -> None:
        while self._running:
            if self._scanner is None or not self._scanner.is_open:
                if not self._connect():
                    time.sleep(RECONNECT_EVERY)
                    continue
            try:
                job, done = self._jobs.get(timeout=0.5)
            except queue.Empty:
                self._health_check()
                continue
            self._run_job(job, done)

    def _run_job(self, job, done) -> None:
        result, error = None, None
        try:
            if self._scanner is None or not self._scanner.is_open:
                raise GM69Error("Scanner not connected")
            result = job(self._scanner)
        except Exception as e:  # report every failure to the UI, never crash the worker
            error = e
            log.warning("job failed: %s", e)
        if done:
            self.events.put(("done", done, result, error))

    def _connect(self) -> bool:
        if self._scanner:
            self._scanner.close()
        transport = self.simulator or SerialTransport(self.port, self.baudrate)
        scanner = Scanner(transport=transport)
        try:
            scanner.open()
        except GM69Error as e:
            self._set_status("disconnected", f"Could not open {self.port_label}")
            log.debug("open failed: %s", e)
            return False
        scanner.on_scan(lambda r: self.events.put(("scan", r)))
        scanner.on_disconnect(lambda e: self._set_status("disconnected", "Scanner unplugged"))
        self._scanner = scanner
        self._set_status("connecting", f"Opened {self.port_label}")
        self._check(scanner)
        if self.status.state == "ready":   # read the settings once on start-up
            self.read_settings(lambda result, error: None)
        return True

    def _check(self, scanner: Scanner) -> bool:
        self._last_check = time.monotonic()
        ok = scanner.ping()
        self._set_status("ready" if ok else "no_response",
                         f"{self.port_label}" if ok else "The port is open but the scanner isn't answering")
        return ok

    def _health_check(self) -> None:
        s = self._scanner
        now = time.monotonic()
        quiet = now - max(s.last_activity, self._last_check)
        if quiet > CHECK_AFTER_IDLE or (self.status.state == "no_response" and now - self._last_check > 2):
            self._check(s)

    def _set_status(self, state: str, detail: str = "") -> None:
        new = Status(state, detail)
        if new != self.status:
            self.status = new
            self.events.put(("status", new))
