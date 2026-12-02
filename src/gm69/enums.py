"""User-facing enumerations. Values match the bit fields in the GM69 register map."""
from enum import IntEnum


class ScanMode(IntEnum):
    MANUAL = 0      # hardware trigger key
    COMMAND = 1     # host triggers via trigger_scan()
    CONTINUOUS = 2  # scans continuously
    SENSING = 3     # auto-scan when image changes (induction)


class LightingMode(IntEnum):
    NORMAL = 0      # on while reading
    ALWAYS_ON = 1
    OFF = 2


class AimingMode(IntEnum):
    NORMAL = 0      # on while reading
    ALWAYS_ON = 1
    OFF = 2
