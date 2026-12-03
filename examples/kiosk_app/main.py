"""YonuKiosk-style barcode reader built on the gm69 SDK.

    python main.py --port COM3                  # Windows
    python main.py --port /dev/ttyACM0          # Linux
    python main.py --simulate                   # no scanner; press F5 to fake a scan
"""
from __future__ import annotations

import argparse
import itertools
import logging
import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))   # use the SDK from this repo if not installed

from app import KioskApp                     # noqa: E402
from config import AppConfig, default_path   # noqa: E402
from scanner_service import ScannerService   # noqa: E402

SAMPLE_CODES = ["4006381333931", "9555123456789", "https://example.com/item/1234", "ABC-123"]


def main() -> None:
    ap = argparse.ArgumentParser(description="GM69 kiosk sample app")
    ap.add_argument("--port", default="COM3" if sys.platform == "win32" else "/dev/ttyACM0")
    ap.add_argument("--baud", type=int, help="override the saved baud rate")
    ap.add_argument("--simulate", action="store_true", help="use the built-in simulated scanner")
    ap.add_argument("--size", default="800x480", help="window size, e.g. 480x320 or 1280x800")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--config", type=Path, default=default_path())
    ap.add_argument("-v", "--verbose", action="store_true", help="log scanner traffic")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(name)s %(message)s")

    config = AppConfig.load(args.config)
    if args.baud:
        config.baudrate = args.baud
    service = ScannerService(args.port, config.baudrate, simulate=args.simulate)

    root = tk.Tk()
    root.title("YonuKiosk")
    root.geometry(args.size)
    root.minsize(480, 320)
    if args.fullscreen:
        root.attributes("-fullscreen", True)
    root.update_idletasks()

    KioskApp(root, service, config, args.config)
    service.start()

    if service.simulator:                         # F5 = pretend a barcode was scanned
        codes = itertools.cycle(SAMPLE_CODES)
        root.bind("<F5>", lambda e: service.simulator.scan(next(codes)))

    root.protocol("WM_DELETE_WINDOW", lambda: (service.stop(), root.destroy()))
    root.mainloop()


if __name__ == "__main__":
    main()
