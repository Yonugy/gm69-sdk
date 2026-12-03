# GM69 SDK – Architecture

A Python library that hides the GM69's serial protocol (Zebra SSI) behind simple functions,
plus a sample touch-screen app built on it.

```
 ┌──────────────────────────────────────────────────────────┐
 │  Your Python application  (e.g. examples/kiosk_app)      │
 └───────────────┬──────────────────────────────────────────┘
                 │  from gm69 import Scanner, ReadMode
 ┌───────────────▼──────────────────────────────────────────┐
 │  gm69.Scanner      public API: set_read_mode(), ...      │  scanner.py
 │  gm69.settings     ScannerSettings + setting → param map │  settings.py, enums.py
 ├──────────────────────────────────────────────────────────┤
 │  gm69.protocol     ssi.py     SSI frames + checksum      │  pure Python, no I/O
 │                    params.py  parameter numbers          │
 │                    parser.py  split replies / barcodes   │
 ├──────────────────────────────────────────────────────────┤
 │  gm69.transport    SerialTransport (pyserial)            │  swappable byte pipe
 │                    SimulatedGM69 (tests, no hardware)    │
 └───────────────┬──────────────────────────────────────────┘
                 │ serial, 9600 8N1 (COM3, /dev/ttyACM0 ...)
            ┌────▼────┐
            │  GM69   │
            └─────────┘
```

## Layers and rules

| Layer | Module | Knows about | Must NOT know about |
|---|---|---|---|
| Transport | `gm69.transport` | bytes, the port | frames, parameters |
| Protocol | `gm69.protocol` | SSI frame layout, checksum, parameter numbers | ports, threads |
| Settings | `gm69.settings` | which parameter and value each setting uses | ports, threads |
| Device API | `gm69.Scanner` | settings + protocol + `Transport` interface, threads | parameter numbers |

Each layer only calls the one below it, so:

* a parameter number changes → edit `protocol/params.py` only
* a new setting → one line each in `params.py` and `settings.py` (see API.md, "Adding a setting")
* a new connection type (TCP, Bluetooth) → add a `Transport` subclass

Applications import only from the top-level `gm69` package; everything else may change.

## SSI protocol

```
host → scanner   PARAM_SEND     [len] C6 04 08 00 [prefix] param value [chk_hi chk_lo]
                 PARAM_REQUEST  [len] C7 04 00 [prefix] param ...       [chk_hi chk_lo]
                 START_DECODE   04 E4 04 00 FF 14      STOP_DECODE  04 E5 04 00 FF 13
scanner → host   CMD_ACK / CMD_NAK, PARAM_SEND with current values (host answers with CMD_ACK)
                 barcodes: plain bytes + CR LF
len      = number of bytes except the 2 checksum bytes
checksum = two's complement of the 16-bit sum of all other bytes
prefix   = F0..F3 for extended parameters, absent otherwise
```

A wake byte (`00`) is sent before requests and decode commands, because the scanner may be
asleep between reads. The parser only looks for SSI frames at the start of a message, never in the
middle of a barcode, so barcode data can't be mistaken for a reply.

## Threading model

`Scanner.open()` starts one reader thread. It parses the byte stream and routes:

* SSI frames go to an internal queue, which the waiting command reads
* barcodes go to the `on_scan()` callbacks and the `read_barcode()` queue

Commands are serialised with a lock, so `Scanner` methods are safe to call from any thread.
Callbacks run on the reader thread.

## The sample app (examples/kiosk_app)

```
main.py              command line, creates the window
app.py               KioskApp: switches screens, pumps scanner events every 20 ms
scanner_service.py   runs the Scanner on a worker thread: reconnects, health checks, jobs
reader_screen.py     landing screen: scanned code, countdown, touch-screen reading
settings_screen.py   draws the settings pages, sends changes, shows toasts
settings_pages.py    WHAT the settings screen shows, as data (add settings here)
widgets.py           themed touch widgets: segmented buttons, toggles, toast, dialog, scrolling
theme.py             themes, fonts, screen-size scaling
config.py            app settings saved as JSON
```

Tkinter is only touched on the main thread. The scanner runs on a worker thread
(`ScannerService`), and results come back through a queue that the UI reads every 20 ms.
A slow or silent scanner therefore never freezes the screen.

## Testing

* `pytest` runs the SDK tests against `SimulatedGM69` (no hardware).
* `tools/fake_scanner.py` runs the same simulator on a pseudo-terminal, so apps can be tested
  through the real `SerialTransport` (Linux/macOS).
* `python examples/kiosk_app/main.py --simulate` runs the app without a scanner (F5 = fake scan).
