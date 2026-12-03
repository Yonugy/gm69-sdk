from abc import ABC, abstractmethod


class Transport(ABC):
    """Minimal byte pipe. Implementations: serial port, simulator, (future) TCP/BLE."""

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    @abstractmethod
    def write(self, data: bytes) -> None: ...

    @abstractmethod
    def read(self, max_bytes: int, timeout: float) -> bytes:
        """Return up to ``max_bytes``; return b"" on timeout. Raise ConnectionError if lost."""

    def set_baudrate(self, baudrate: int) -> None:
        """Change the line speed (only meaningful for serial ports)."""
