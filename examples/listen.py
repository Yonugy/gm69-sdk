"""Print every barcode.  Usage: python listen.py COM3   (or /dev/ttyACM0)"""
import sys
import time

from gm69 import Scanner

port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"

with Scanner(port) as s:
    s.on_scan(lambda r: print(f"{time.strftime('%X')}  {r.text!r}"))
    print("waiting for scans, Ctrl+C to quit")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
