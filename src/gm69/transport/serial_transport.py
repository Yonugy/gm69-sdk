from .base import Transport
from ..exceptions import ConnectionError


class SerialTransport(Transport):
    """USB CDC-ACM (/dev/ttyACM*) or UART (/dev/ttyS*, /dev/ttyUSB*) via pyserial."""

    def __init__(self, port: str, baudrate: int = 9600):
        self.port = port
        self.baudrate = baudrate
        self._ser = None

    def open(self) -> None:
        import serial  # lazy: lets tests/simulator run without pyserial

        try:
            self._ser = serial.Serial(self.port, self.baudrate, timeout=0.05, write_timeout=1.0)
            try:  # some USB CDC devices only transmit while DTR is asserted
                self._ser.dtr = True
                self._ser.rts = True
            except (serial.SerialException, OSError):
                pass  # not supported (e.g. pseudo-terminals)
            self._ser.reset_input_buffer()
        except (serial.SerialException, OSError) as e:
            raise ConnectionError(f"cannot open {self.port}: {e}") from e

    def close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            finally:
                self._ser = None

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def set_baudrate(self, baudrate: int) -> None:
        self.baudrate = baudrate
        if self.is_open:
            self._ser.baudrate = baudrate

    def write(self, data: bytes) -> None:
        if not self.is_open:
            raise ConnectionError("port not open")
        try:
            self._ser.write(data)
            self._ser.flush()
        except Exception as e:
            raise ConnectionError(f"write failed: {e}") from e

    def read(self, max_bytes: int, timeout: float) -> bytes:
        if not self.is_open:
            raise ConnectionError("port not open")
        try:
            # Only touch the timeout when it changes: on Windows every assignment
            # reconfigures the whole port, which disrupts concurrent writes.
            if self._ser.timeout != timeout:
                self._ser.timeout = timeout
            first = self._ser.read(1)
            if not first:
                return b""
            waiting = min(self._ser.in_waiting, max_bytes - 1)
            return first + (self._ser.read(waiting) if waiting else b"")
        except Exception as e:  # USB unplug surfaces as SerialException/OSError
            raise ConnectionError(f"read failed: {e}") from e
