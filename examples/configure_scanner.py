"""Provisioning script: configure a scanner and persist to flash.

    python configure_scanner.py /dev/ttyACM0
"""
import sys

from gm69 import AimingMode, LightingMode, ScanMode, Scanner

target = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
scanner = Scanner(target)

with scanner as s:
    print("before:", s.get_settings())
    s.set_scan_mode(ScanMode.COMMAND)      # app triggers scans with trigger_scan()
    s.set_lighting(LightingMode.NORMAL)
    s.set_aiming(AimingMode.NORMAL)
    s.set_buzzer(True)
    s.set_read_timeout(5.0)
    s.save_settings()                      # survive power cycle
    print("after: ", s.get_settings())
