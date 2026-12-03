# GM69 SDK – API Reference

Version 0.2.0 · Python 3.8+ · depends on `pyserial` · protocol: Zebra SSI

```python
from gm69 import (Scanner, ScannerSettings, ScanResult,
                  ReadMode, LightMode, Volume, Sensitivity, DuplicateFilter, BaudRate, Symbology,
                  GM69Error)
```

Everything listed under sections 1–4 can be imported straight from `gm69`. Sections 5 and 6 cover
internal modules for testing and extending the SDK.

> **Hardware status.** Receiving barcodes is confirmed on a real GM69 (Windows, COM3,
> 9600 baud). The SSI commands are byte-for-byte identical to the YonuKiosk C app's (all 62
> setting frames and both settings requests were compared against its C frame builder). They
> have only been tested against the simulator and a fake scanner on a pseudo-terminal, not
> yet on a real GM69 from Python.

---

## Contents

1. [Scanner](#1-scanner)
   - [Constructor](#11-constructor)
   - [Connection](#12-connection)
   - [Receiving barcodes](#13-receiving-barcodes)
   - [Reading settings](#14-reading-settings)
   - [Changing settings](#15-changing-settings)
   - [Touch screen (host) mode](#16-touch-screen-host-mode)
   - [Low level](#17-low-level)
   - [Attributes](#18-attributes)
2. [ScannerSettings](#2-scannersettings)
3. [ScanResult](#3-scanresult)
4. [Enums](#4-enums)
5. [Exceptions](#5-exceptions)
6. [Advanced: transports](#6-advanced-transports)
7. [Advanced: protocol](#7-advanced-protocol)
8. [Logging](#8-logging)
9. [Threading notes](#9-threading-notes)

---

## 1. Scanner

`class gm69.Scanner`

The main class. It opens the serial port and starts a background thread that receives barcodes
and the scanner's replies.

### 1.1 Constructor

```python
Scanner(port=None, *, baudrate=9600, transport=None, timeout=1.0, idle_flush=0.1)
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `port` | `str` or `None` | `None` | Serial port. Windows `"COM3"`, Linux `"/dev/ttyACM0"`. Required unless `transport` is given. |
| `baudrate` | `int` | `9600` | Must match the scanner (GM69 factory setting: 9600, 8N1). |
| `transport` | `Transport` or `None` | `None` | Use this instead of opening `port`, e.g. `SimulatedGM69()` for tests. |
| `timeout` | `float` | `1.0` | Seconds to wait for the scanner's ACK or reply to a command. |
| `idle_flush` | `float` | `0.1` | Seconds of silence after which received bytes count as a complete barcode (only matters if the scanner sends no CR/LF after a barcode). |

**Raises:** `ValueError` if neither `port` nor `transport` is given.

Creating a `Scanner` does **not** open the port. Call `open()` or use a `with` block.

---

### 1.2 Connection

| Member | Returns | Description |
|---|---|---|
| `open()` | `Scanner` | Opens the port and starts the reader thread. Raises `ConnectionError` if the port is missing or in use. |
| `close()` | `None` | Stops the reader thread and closes the port. Safe to call more than once. |
| `is_open` *(property)* | `bool` | `True` while the port is open and the reader runs. `False` after `close()` or an unplug. |
| `ping(timeout=1.0)` | `bool` | `True` if the scanner answers a small request. Never raises. Use it to detect a silent scanner. |
| `with Scanner(...) as s:` | | Calls `open()` on entry and `close()` on exit. Recommended. |

---

### 1.3 Receiving barcodes

Barcodes arrive in every read mode. Use either style, or both.

#### `read_barcode(timeout=None) -> ScanResult | None`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `timeout` | `float` or `None` | `None` | Maximum seconds to wait. `None` waits forever. |

Returns the next [`ScanResult`](#3-scanresult), or `None` on timeout. Up to 256 unread barcodes
are buffered; the oldest is dropped when the buffer is full.

#### `on_scan(callback) -> Callable[[], None]`

| Parameter | Type | Description |
|---|---|---|
| `callback` | `Callable[[ScanResult], None]` | Called for every barcode, on the reader thread. |

Returns a function with no parameters; call it to unregister. Exceptions raised in the callback
are logged and ignored.

#### `on_disconnect(callback) -> None`

| Parameter | Type | Description |
|---|---|---|
| `callback` | `Callable[[Exception], None]` | Called once if the connection is lost (USB unplugged). |

After a disconnect, `is_open` is `False`. To reconnect, call `close()` then `open()`.

---

### 1.4 Reading settings

#### `read_settings(timeout=None) -> ScannerSettings`

Asks the scanner for its current settings (SSI `PARAM_REQUEST`, two frames).

| Parameter | Type | Default | Description |
|---|---|---|---|
| `timeout` | `float` or `None` | `None` | Seconds to wait for each reply. `None` uses `Scanner.timeout`. |

**Returns:** a [`ScannerSettings`](#2-scannersettings). Settings the scanner doesn't report stay `None`.
**Raises:** `TimeoutError` if the scanner reports nothing at all.

```python
s = scanner.read_settings()
print(s.read_mode, s.volume)          # ReadMode.CONTINUOUS Volume.HIGH
print(s.known())                      # dict of the settings that were reported
```

---

### 1.5 Changing settings

Every change is **permanent**: the scanner keeps it after power-off. No separate save step is needed.

**Return value of every `set_*` method** (`bool`):

| Value | Meaning |
|---|---|
| `True` | The scanner acknowledged the change (SSI ACK). |
| `False` | The command was sent but the scanner didn't answer within `timeout`. The change was probably applied, but it isn't confirmed. |

**Raises** (all `set_*` methods):

| Exception | When |
|---|---|
| `ValueError` | The value isn't one of the allowed choices. |
| `CommandError` | The scanner rejected the change (SSI NAK). |
| `ConnectionError` | The scanner isn't open. |

#### Scan

| Method | Parameter | Allowed values | Description |
|---|---|---|---|
| `set_read_mode(mode)` | `ReadMode` | see [ReadMode](#readmode) | What starts a scan. |
| `set_duplicate_filter(value)` | `DuplicateFilter` | see [DuplicateFilter](#duplicatefilter) | How long the same code is ignored after it was read. |
| `set_scan_timeout(seconds)` | `int` | `3`, `5`, `10`, `20`, `0` (never) | How long the scanner keeps trying to read one code. |
| `set_pause_between_reads(seconds)` | `float` | `0`–`25.5`, steps of `0.1` | Continuous mode: rest time before looking for the next code. |
| `set_sensitivity(value)` | `Sensitivity` | `HIGH`, `MEDIUM`, `LOW` | Auto-sense mode: how easily something in front starts a scan. |
| `set_autosense_wait(seconds)` | `float` | `0.3`, `0.5`, `1.0` (any `0`–`25.5`) | Auto-sense mode: how long the code must be still before reading. |
| `set_symbology(symbology, enabled)` | `Symbology`, `bool` | | Turn a barcode type group on or off. |

#### Lights

| Method | Parameter | Description |
|---|---|---|
| `set_illumination(mode)` | `LightMode` | Illumination LED: `AUTO` (only while reading), `ON`, `OFF`. |
| `set_aiming(mode)` | `LightMode` | Red aiming line: `AUTO`, `ON`, `OFF`. |
| `set_aimer_blink(enabled)` | `bool` | Blink the aiming light. Has no effect when aiming is `OFF`. |
| `set_good_read_led(enabled)` | `bool` | Light that flashes after a successful read. |

#### Sound

| Method | Parameter | Description |
|---|---|---|
| `set_volume(volume)` | `Volume` | `LOW`, `MEDIUM`, `HIGH`. |
| `set_good_read_beep(enabled)` | `bool` | Beep after each successful read. |
| `set_power_on_beep(enabled)` | `bool` | Beep when the scanner switches on. |
| `set_mute(muted)` | `bool` | Silent mode: all scanner sounds off. The other sound settings are kept for when you unmute. |

#### System

| Method | Parameter | Description |
|---|---|---|
| `set_baud_rate(baud)` | `BaudRate` | Changes the scanner's baud rate, then switches this side of the connection to match. If the scanner can't use that speed, the connection is lost until you switch back. |
| `set_setup_barcodes(enabled)` | `bool` | Whether the scanner reacts to setup barcodes from the manual. Turn off so customers can't change settings. |
| `factory_reset()` | – | Restores factory settings (continuous mode, 9600 baud), then turns the CR LF terminator back on, which the SDK needs to separate barcodes. Returns `bool` like the `set_*` methods. |

#### Generic

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `apply(name, value)` | `name: str` (a [`ScannerSettings`](#2-scannersettings) field), `value` | `bool` | Same as the matching `set_*` method. Useful for table-driven UIs: `scanner.apply("volume", Volume.LOW)`. Raises `ValueError` for an unknown name. |
| `apply_settings(settings)` | `settings: ScannerSettings` | `dict[str, bool]` | Sends every known (non-`None`) value except `baud_rate`. Returns `{name: confirmed}`. |

```python
scanner.set_read_mode(ReadMode.HOST)
scanner.set_symbology(Symbology.QR, False)
ok = scanner.set_volume(Volume.LOW)
if not ok:
    print("sent, but the scanner didn't confirm")
```

---

### 1.6 Touch screen (host) mode

With `ReadMode.HOST`, the scanner only reads when the app tells it to.

| Method | Returns | Description |
|---|---|---|
| `start_decode()` | `bool` | Start reading (SSI `START_DECODE`, `04 E4 04 00 FF 14`). The scanner stops by itself after a successful read or when the scan timeout runs out. |
| `stop_decode()` | `bool` | Stop reading (`04 E5 04 00 FF 13`). |

Both send a wake byte first, because the scanner may be asleep between reads. They return `True` if
the scanner acknowledged the command.

---

### 1.7 Low level

For parameters the SDK doesn't wrap yet. Parameter numbers are in the GM69 manual, Appendix 6.

| Method | Parameters | Returns | Description |
|---|---|---|---|
| `send_param(param, value, permanent=True)` | `param: Param`, `value: int` (0–255), `permanent: bool` | `bool` | Send one `PARAM_SEND`. `True` = ACK, `False` = no answer; raises `CommandError` on NAK. With `permanent=False` the change is lost at power-off. |
| `request_params(params, timeout=None)` | `params: Iterable[Param]`, `timeout: float` | `dict[Param, int]` | Ask for current values. Returns the values the scanner reported (may be fewer than asked for). |

```python
from gm69.protocol import Param
scanner.send_param(Param(0x8A), 0x04)                   # read mode = continuous
scanner.request_params([Param(0x0C, prefix=0xF2)])      # {Param(F2 0C): 0}
```

---

### 1.8 Attributes

| Attribute | Type | Description |
|---|---|---|
| `timeout` | `float` | Reply timeout in seconds. Can be changed at any time. |
| `last_activity` | `float` | `time.monotonic()` of the last byte received. Useful for "scanner is quiet" checks. |

---

## 2. ScannerSettings

`class gm69.ScannerSettings` *(dataclass)*

A snapshot of the scanner's settings, returned by `read_settings()`. Every field is `None` when
unknown.

| Field | Type | Values |
|---|---|---|
| `read_mode` | `ReadMode` | |
| `duplicate_filter` | `DuplicateFilter` | |
| `scan_timeout` | `int` | `3`, `5`, `10`, `20`, `0` = never |
| `pause_between_reads` | `float` | seconds |
| `sensitivity` | `Sensitivity` | |
| `autosense_wait` | `float` | seconds |
| `codes_1d`, `codes_qr`, `codes_datamatrix`, `codes_pdf417` | `bool` | barcode types on/off |
| `illumination`, `aiming` | `LightMode` | |
| `aimer_blink`, `good_read_led` | `bool` | |
| `volume` | `Volume` | |
| `good_read_beep`, `power_on_beep`, `mute` | `bool` | |
| `baud_rate` | `BaudRate` | |
| `setup_barcodes` | `bool` | |

| Method | Returns | Description |
|---|---|---|
| `known()` | `dict[str, Any]` | Only the fields that aren't `None`. |

---

## 3. ScanResult

`class gm69.ScanResult` *(frozen dataclass)*

| Field / property | Type | Description |
|---|---|---|
| `data` | `bytes` | Raw barcode bytes, without the trailing CR/LF. |
| `timestamp` | `float` | When it was received (`time.time()`). |
| `text` | `str` *(property)* | `data` decoded as UTF-8 (invalid bytes become `�`). |

---

## 4. Enums

All are standard `Enum`s. Use the members, e.g. `ReadMode.CONTINUOUS`.

### ReadMode

| Member | Description |
|---|---|
| `TRIGGER` | Press the trigger once to read one code. |
| `HOLD` | Keeps scanning while the trigger is held down. |
| `CONTINUOUS` | Always scanning. Factory default. |
| `AUTO_SENSE` | Starts when something is held in front of the scanner. |
| `HOST` | The app starts/stops reading with `start_decode()` / `stop_decode()` ("touch screen" mode). |

### LightMode

`AUTO` (on only while reading), `ON` (always on), `OFF` (always off).

### Volume

`LOW`, `MEDIUM`, `HIGH`.

### Sensitivity

`HIGH`, `MEDIUM`, `LOW`.

### DuplicateFilter

| Member | Description |
|---|---|
| `OFF` | Every read is reported, even repeats. |
| `HALF_SECOND`, `ONE_SECOND`, `THREE_SECONDS`, `FIVE_SECONDS`, `SEVEN_SECONDS` | The same code is ignored for that long after it is read. |
| `ONCE` | A code is reported once, then ignored until a different code is read. |

### BaudRate

`B9600`, `B19200`, `B38400`, `B57600`, `B115200`. `.value` is the number, e.g. `BaudRate.B9600.value == 9600`.

### Symbology

| Member | Covers |
|---|---|
| `CODE_1D` | EAN, UPC, Code 128, Code 39 and other 1D codes |
| `QR` | QR Code |
| `DATA_MATRIX` | Data Matrix |
| `PDF417` | PDF417 |

---

## 5. Exceptions

```
GM69Error
├── ConnectionError   port missing, in use, or connection lost
├── TimeoutError      scanner did not answer a request (read_settings)
├── ProtocolError     malformed data (handled internally; rarely seen)
└── CommandError      scanner rejected a command (NAK)
```

| Exception | Typical cause and fix |
|---|---|
| `gm69.ConnectionError` | Wrong port name, another program has the port open, USB unplugged, or on Linux the user isn't in the `dialout` group. |
| `gm69.TimeoutError` | The scanner didn't answer: wrong baud rate, scanner without power, or a cable problem. |
| `gm69.CommandError` | The scanner doesn't accept that parameter or value. |

> `gm69.ConnectionError` and `gm69.TimeoutError` are **not** Python's built-ins with the same
> names. Import them from `gm69`, or catch `GM69Error`.

---

## 6. Advanced: transports

`from gm69.transport import Transport, SerialTransport, SimulatedGM69`

### `SerialTransport(port, baudrate=9600)`

The default transport (pyserial, 8N1). Turns DTR/RTS on where the port supports it.

### `SimulatedGM69(sim_barcode=b"SIM-0001")`

An in-memory GM69 that speaks SSI: it stores parameters, ACKs changes, answers requests and
handles `START_DECODE`.

| Member | Type | Description |
|---|---|---|
| `scan(text)` | `str -> None` | Pretend a barcode was read. |
| `inject(raw)` | `bytes -> None` | Pretend the scanner sent these raw bytes. |
| `sim_barcode` | `bytes` | Barcode sent after `start_decode()` in `HOST` mode. |
| `params` | `dict[Param, int]` | Current parameter values. |
| `silent` | `bool` | `True`: ignore all commands, like a scanner that stopped answering. |
| `ack_params` | `bool` | `False`: apply changes without sending ACK. |
| `received` | `list[bytes]` | Every frame received from the host, for test assertions. |
| `baudrate` | `int` | Last baud rate set by the host. |

For testing through a real serial port without hardware, `tools/fake_scanner.py` runs the same
simulator on a pseudo-terminal (Linux/macOS).

### `Transport` (abstract base class)

Subclass it for another connection type (TCP, Bluetooth...).

| Method | Must do |
|---|---|
| `open()` | Open; raise `gm69.ConnectionError` on failure. |
| `close()` | Close; safe to call twice. |
| `is_open` *(property)* | Report whether it is open. |
| `write(data: bytes)` | Send all bytes; raise `gm69.ConnectionError` if lost. |
| `read(max_bytes: int, timeout: float) -> bytes` | Return up to `max_bytes`, or `b""` on timeout; raise `gm69.ConnectionError` if lost. |
| `set_baudrate(baudrate: int)` | Optional: change the line speed. |

---

## 7. Advanced: protocol

`from gm69.protocol import ssi, params, Param, Frame, Opcode, StreamParser`

| Name | Description |
|---|---|
| `Param(number, prefix=0)` | A parameter address. `prefix` is `0xF0`–`0xF3` for extended parameters. |
| `params` | The parameter table, e.g. `params.READ_MODE`, `params.MUTE`. The only place parameter numbers live. |
| `ssi.param_send(param, value, permanent=True) -> bytes` | `[len] C6 04 08 00 [prefix] param value [chk]` |
| `ssi.param_request(params) -> bytes` | `[len] C7 04 00 [params] [chk]` |
| `ssi.start_decode()`, `ssi.stop_decode()`, `ssi.ack()` | Fixed 6-byte commands. |
| `ssi.checksum(data) -> bytes` | Two's complement of the 16-bit byte sum, big-endian. |
| `ssi.decode_frame(raw) -> Frame` | Parse and check one message. Raises `ProtocolError`. |
| `Frame` | `opcode`, `source`, `status`, `payload`, `is_ack`, `is_nak`, `param_values()`. |
| `Opcode` | `PARAM_SEND`, `PARAM_REQUEST`, `CMD_ACK`, `CMD_NAK`, `START_DECODE`, `STOP_DECODE`. |
| `StreamParser` | Splits the serial byte stream into `Frame`s and `ScanResult`s. |

### Adding a setting

1. Add its parameter to `gm69/protocol/params.py`.
2. Add a field to `ScannerSettings` in `gm69/settings.py`.
3. Add one line to `SETTINGS` in the same file (`_enum`, `_switch`, `_choice` or `_tenths`).
4. Optional: add a `set_xxx()` method to `Scanner`. `apply("xxx", value)` already works.

---

## 8. Logging

Logger name `gm69`. At `DEBUG`, every frame sent (`TX ...`) and every chunk received
(`RX ...`) is logged.

```python
import logging
logging.basicConfig(level=logging.DEBUG, format="%(name)s %(message)s")
```

---

## 9. Threading notes

- `open()` starts one reader thread; `close()` stops it.
- All `Scanner` methods are thread-safe; one command is sent at a time.
- `on_scan` / `on_disconnect` callbacks run **on the reader thread**:
  - keep them short
  - don't call `set_*` / `read_settings()` from inside one; they wait for a reply that only the
    reader thread can deliver, so they would time out
  - for GUIs, hand results to the GUI thread (see `examples/kiosk_app/scanner_service.py`, which
    runs the scanner on a worker thread and passes events to Tkinter through a queue)
