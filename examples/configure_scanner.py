"""Provisioning script: configure a scanner and persist to flash.

Direct mode (gm69d NOT running):   python configure_scanner.py /dev/ttyACM0
Via bridge (gm69d running):        python configure_scanner.py unix:/run/gm69/gm69.sock
"""
import sys

from gm69 import AimingMode, LightingMode, RemoteScanner, ScanMode, Scanner

target = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
scanner = RemoteScanner(target[5:]) if target.startswith("unix:") else Scanner(target)

with scanner as s:
    print("before:", s.get_settings())
    s.set_scan_mode(ScanMode.COMMAND)      # LVGL app triggers scans
    s.set_lighting(LightingMode.NORMAL)
    s.set_aiming(AimingMode.NORMAL)
    s.set_buzzer(True)
    s.set_read_timeout(5.0)
    s.save_settings()                      # survive power cycle
    print("after: ", s.get_settings())
