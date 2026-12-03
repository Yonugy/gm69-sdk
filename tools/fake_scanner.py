"""Fake GM69 on a pseudo-terminal (Linux/macOS), for testing apps through the
real serial port code without hardware.

    python tools/fake_scanner.py
    -> prints e.g. "/dev/pts/5"; start your app with --port /dev/pts/5
    -> type a line and press Enter to "scan" it; type "unplug" / "silent" / "answer"

It answers SSI commands exactly like gm69.transport.SimulatedGM69.
"""
import os
import pty
import select
import sys
import threading
import time
import tty
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gm69.transport import SimulatedGM69  # noqa: E402


def main() -> None:
    master, slave = pty.openpty()
    tty.setraw(slave)
    print(os.ttyname(slave), flush=True)
    sim = SimulatedGM69()
    sim.open()

    def to_host():                      # scanner -> app
        while True:
            data = sim.read(256, 0.05)
            if data:
                os.write(master, data)

    threading.Thread(target=to_host, daemon=True).start()
    while True:
        ready, _, _ = select.select([master, sys.stdin], [], [], 0.05)
        if master in ready:             # app -> scanner
            try:
                sim.write(os.read(master, 256))
            except Exception as e:      # keep going on garbage, like a real scanner
                print(f"ignored: {e}", file=sys.stderr, flush=True)
        if sys.stdin in ready:
            line = sys.stdin.readline()
            if not line:
                time.sleep(3600)        # stdin closed: keep serving the port
                continue
            cmd = line.strip()
            if cmd == "silent":
                sim.silent = True
            elif cmd == "answer":
                sim.silent = False
            elif cmd:
                sim.scan(cmd)


if __name__ == "__main__":
    main()
