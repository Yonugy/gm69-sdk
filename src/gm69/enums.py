"""User-facing choices. Each member's ``value`` is the byte the scanner uses."""
from enum import Enum


class ReadMode(Enum):
    TRIGGER = 0x02      # press the trigger once to read one code
    HOLD = 0x00         # scans while the trigger is held down
    CONTINUOUS = 0x04   # always scanning (factory default)
    AUTO_SENSE = 0x09   # starts when something is held in front of it
    HOST = 0x08         # the app starts/stops reading with start_decode()/stop_decode()


class LightMode(Enum):
    AUTO = 0x00         # on only while reading
    ON = 0x01
    OFF = 0x02


class Volume(Enum):
    LOW = 0x02
    MEDIUM = 0x01
    HIGH = 0x00


class Sensitivity(Enum):
    HIGH = 0x01
    MEDIUM = 0x02
    LOW = 0x03


class DuplicateFilter(Enum):
    """How long the same code is ignored after it was read."""
    OFF = "off"
    HALF_SECOND = "0.5s"
    ONE_SECOND = "1s"
    THREE_SECONDS = "3s"
    FIVE_SECONDS = "5s"
    SEVEN_SECONDS = "7s"
    ONCE = "once"       # never read the same code twice in a row


class BaudRate(Enum):
    B9600 = 9600
    B19200 = 19200
    B38400 = 38400
    B57600 = 57600
    B115200 = 115200


class Symbology(Enum):
    """Barcode type groups that can be turned on or off."""
    CODE_1D = "codes_1d"            # EAN, UPC, Code 128, Code 39 and others
    QR = "codes_qr"
    DATA_MATRIX = "codes_datamatrix"
    PDF417 = "codes_pdf417"
