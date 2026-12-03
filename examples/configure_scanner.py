"""Configure a scanner and show its settings.

    python configure_scanner.py COM3            # Windows
    python configure_scanner.py /dev/ttyACM0    # Linux

Changes are permanent: the scanner keeps them after power-off.
"""
import sys

from gm69 import DuplicateFilter, LightMode, ReadMode, Scanner, Volume

port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"

with Scanner(port) as s:
    print("before:", s.read_settings().known())
    s.set_read_mode(ReadMode.CONTINUOUS)
    s.set_duplicate_filter(DuplicateFilter.THREE_SECONDS)
    s.set_illumination(LightMode.AUTO)
    s.set_aiming(LightMode.ON)
    s.set_volume(Volume.MEDIUM)
    print("after: ", s.read_settings().known())
