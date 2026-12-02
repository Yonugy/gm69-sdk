"""Print every barcode. Usage: python listen.py /dev/ttyACM0"""
import sys
import time

from gm69 import Scanner

target = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
scanner = Scanner(target)

with scanner as s:
    s.on_scan(lambda r: print(f"{time.strftime('%X')}  {r.text!r}"))
    print("waiting for scans, Ctrl+C to quit")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
