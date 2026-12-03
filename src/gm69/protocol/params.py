"""GM69 parameter table: every setting the SDK knows, with its SSI address and values.

This is the ONLY file that knows parameter numbers. Values come from the GM69 manual,
Appendix 6, as used by the YonuKiosk C app. To support a new setting, add it here
and in ``gm69.settings``.
"""
from .ssi import Param

READ_MODE = Param(0x8A)
DUPLICATE_FILTER = Param(0xC9, 0xF2)          # quick options: off, 1/3/5/7 s, once
DUPLICATE_FILTER_HALF_S = Param(0x03, 0xF3)   # the 0.5 s option uses its own parameter
SCAN_TIMEOUT = Param(0xFA, 0xF2)
PAUSE_BETWEEN_READS = Param(0x89)             # continuous mode, 0.1 s units
SENSITIVITY = Param(0x04, 0xF2)               # auto-sense mode
AUTOSENSE_WAIT = Param(0x02, 0xF3)            # auto-sense mode, 0.1 s units

CODES_1D = Param(0x11, 0xF2)
CODES_QR = Param(0x25, 0xF0)
CODES_DATAMATRIX = Param(0x24, 0xF0)
CODES_PDF417 = Param(0x0F)

ILLUMINATION = Param(0x02, 0xF2)
AIMING = Param(0x03, 0xF2)
AIMER_BLINK = Param(0xB8, 0xF2)               # NOTE: 0 = blink, 1 = steady
GOOD_READ_LED = Param(0x0B, 0xF2)

VOLUME = Param(0x8C)
GOOD_READ_BEEP = Param(0x38)
POWER_ON_BEEP = Param(0x0D, 0xF2)
MUTE = Param(0x0C, 0xF2)                      # 1 = all sounds off

BAUD_RATE = Param(0x9C)
SETUP_BARCODES = Param(0xEC)

TERMINATOR = Param(0x05, 0xF2)                # 1 = CR LF after each barcode
TERMINATOR_CR_LF = 0x01
FACTORY_RESET = Param(0xFF, 0xF2)
FACTORY_RESET_VALUE = 0x00
