"""Exception hierarchy. Catch ``GM69Error`` to handle every SDK error."""


class GM69Error(Exception):
    """Base class for all SDK errors."""


class ConnectionError(GM69Error):  # noqa: A001 - intentionally scoped to the SDK
    """The serial port / bridge socket could not be opened or was lost."""


class TimeoutError(GM69Error):  # noqa: A001
    """The scanner did not answer a command in time."""


class ProtocolError(GM69Error):
    """A malformed frame or bad CRC was received."""


class CommandError(GM69Error):
    """The scanner answered, but rejected the command."""
