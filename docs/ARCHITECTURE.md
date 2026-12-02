# GM69 SDK – Architecture

A Python library that hides the GM69 serial protocol behind simple functions.
A Python application imports `gm69`, opens a `Scanner`, and calls methods.

```
 ┌──────────────────────────────────────────────────────────┐
 │  Your Python application                                 │
 └───────────────┬──────────────────────────────────────────┘
                 │  from gm69 import Scanner, ScanMode
 ┌───────────────▼──────────────────────────────────────────┐
 │  gm69.Scanner        public API: set_scan_mode(), ...    │  scanner.py, enums.py,
 │                      events: on_scan(), read_barcode()   │  exceptions.py
 ├──────────────────────────────────────────────────────────┤
 │  gm69.protocol       frame.py   encode/decode + CRC16    │  pure Python, no I/O
 │                      registers.py  register map          │
 │                      parser.py  split replies/barcodes   │
 ├──────────────────────────────────────────────────────────┤
 │  gm69.transport      SerialTransport (pyserial)          │  swappable byte pipe
 │                      SimulatedGM69 (tests, no hardware)  │
 └───────────────┬──────────────────────────────────────────┘
                 │ USB virtual COM (/dev/ttyACM0)
            ┌────▼────┐
            │  GM69   │
            └─────────┘
```

## Layers and rules

| Layer | Module | Knows about | Must NOT know about |
|---|---|---|---|
| Transport | `gm69.transport` | bytes, the port | frames, registers |
| Protocol | `gm69.protocol` | frame layout, CRC, register addresses | ports, threads |
| Device API | `gm69.Scanner` | protocol + `Transport` interface, threads | register details beyond `registers.py` constants |

Each layer only calls downward, so:

* a different firmware register layout means editing `protocol/registers.py` only
* a new connection type (TCP, RS-485 adapter) means adding a `Transport` subclass
* a new feature means adding a method to `Scanner`

Applications import only from the top-level `gm69` package (`__all__`); everything
else is internal and may change.

## Serial protocol

```
cmd : 7E 00 | type(07 read, 08 write, 09 save) | len | addr(2) | data | CRC16(2)
rsp : 02 00 | status | len | data | CRC16(2)
CRC : CRC-16/XMODEM over everything after the 2-byte header ("AB CD" = skip check)
scan: raw barcode bytes + CR/LF (or an idle gap if no suffix is configured)
```

## Threading model

`Scanner.open()` starts one background reader thread. It parses the byte stream and routes:

* a `Response` goes to an internal queue, which unblocks the method waiting for it
* a `ScanResult` goes to the `on_scan()` callbacks and the `read_barcode()` queue

Commands are serialised with a lock, so `Scanner` methods are safe to call from
any thread. Scan callbacks run on the reader thread: keep them short, or hand
work off to your own queue or thread. A callback that raises is logged and does not stop
the reader. If the USB device is unplugged, the reader stops and calls the
`on_disconnect()` callbacks. Your application can then `close()` and `open()` again.

## Error model

Every SDK error subclasses `GM69Error`:
`ConnectionError` (port missing or lost), `TimeoutError` (no reply),
`ProtocolError` (bad frame or CRC), `CommandError` (scanner rejected a command).

## Testing

`SimulatedGM69` behaves like the device (registers, save, trigger producing a
barcode), so the whole SDK, and your application, can be tested without hardware:

```python
from gm69 import Scanner
from gm69.transport import SimulatedGM69
with Scanner(transport=SimulatedGM69(b"TEST123")) as s: ...
```
