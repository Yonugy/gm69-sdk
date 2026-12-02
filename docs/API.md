# GM69 SDK – API Reference

Version 0.1.0 · Python 3.8+ · depends on `pyserial`

```python
from gm69 import Scanner, ScanMode, LightingMode, AimingMode, ScanResult, GM69Error
```

Everything listed under **Public API** can be imported straight from `gm69`. The
**Advanced** section covers internal modules for testing and extending the SDK.

> **Hardware status.** Receiving barcodes (`read_barcode`, `on_scan`) is confirmed working
> with a real GM69 on Windows (COM3, 9600 baud). The **configuration functions**
> (everything that sends a command: `set_*`, `get_*`, `trigger_scan`, `save_settings`,
> `factory_reset`, `read_register`, `write_register`, `update_bits`) are **not yet
> confirmed** on real hardware: the test unit did not answer the command format. These
> functions are marked ⚠ below. They raise `TimeoutError` until the command format is
> confirmed against the GM69 manual.

---

## Contents

1. [Scanner](#1-scanner)
   - [Constructor](#11-constructor)
   - [Connection](#12-connection)
   - [Receiving barcodes](#13-receiving-barcodes)
   - [Configuration](#14-configuration)
   - [Low-level register access](#15-low-level-register-access)
   - [Attributes](#16-attributes)
2. [ScanResult](#2-scanresult)
3. [Enums](#3-enums)
4. [Exceptions](#4-exceptions)
5. [Advanced: transports](#5-advanced-transports)
6. [Advanced: protocol](#6-advanced-protocol)
7. [Logging](#7-logging)
8. [Threading notes](#8-threading-notes)

---

## 1. Scanner

`class gm69.Scanner`

The main class. It opens the serial port and starts a background thread that receives
barcodes and command replies.

### 1.1 Constructor

```python
Scanner(port=None, *, baudrate=9600, transport=None, timeout=1.0, use_crc=True, idle_flush=0.1)
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `port` | `str` or `None` | `None` | Serial port name. Windows: `"COM3"`. Linux: `"/dev/ttyACM0"`. Required unless `transport` is given. |
| `baudrate` | `int` | `9600` | Baud rate. Must match the scanner's setting when using a UART or USB-to-serial adapter. Ignored by USB virtual COM ports. |
| `transport` | `Transport` or `None` | `None` | Use this byte transport instead of opening `port`, for example `SimulatedGM69()` for tests. If given, `port` and `baudrate` are ignored. |
| `timeout` | `float` | `1.0` | Seconds to wait for the scanner to reply to a command before raising `TimeoutError`. |
| `use_crc` | `bool` | `True` | `True`: send a real CRC-16 checksum with each command. `False`: send `AB CD`, which tells the scanner to skip the checksum check. |
| `idle_flush` | `float` | `0.1` | Seconds of silence after which received bytes count as a complete barcode. Only matters if the scanner is set to send no CR/LF after each barcode. |

**Raises:** `ValueError` if neither `port` nor `transport` is given.

Creating a `Scanner` does **not** open the port. Call `open()` or use a `with` block.

```python
scanner = Scanner("COM3")
scanner = Scanner("/dev/ttyUSB0", baudrate=115200)
scanner = Scanner(transport=SimulatedGM69())
```

---

### 1.2 Connection

#### `open() -> Scanner`

Opens the port and starts the background reader thread. Returns the scanner itself, so you
can write `s = Scanner("COM3").open()`.

**Raises:** `ConnectionError` if the port doesn't exist or is in use by another program.

#### `close() -> None`

Stops the reader thread and closes the port. Safe to call more than once.

#### `is_open -> bool` *(property)*

`True` while the port is open and the reader thread is running. Becomes `False` after
`close()` or after the device is unplugged.

#### Context manager

`with Scanner(...) as s:` calls `open()` on entry and `close()` on exit, even if an
exception is raised. This is the recommended way to use the class.

```python
with Scanner("COM3") as s:
    ...
```

---

### 1.3 Receiving barcodes

Barcodes are received in every scan mode: when the trigger button is pressed, in
continuous mode, or after `trigger_scan()`. There are two ways to get them, and you can use
both at once.

#### `read_barcode(timeout=None) -> ScanResult | None`

Waits for the next barcode and returns it.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `timeout` | `float` or `None` | `None` | Maximum seconds to wait. `None` waits forever. |

**Returns:** a [`ScanResult`](#2-scanresult), or `None` if `timeout` passed with no barcode.

Barcodes are buffered: up to 256 unread barcodes are kept, and the oldest is dropped
when the buffer is full.

```python
result = s.read_barcode(timeout=5)
if result:
    print(result.text)
```

#### `on_scan(callback) -> Callable[[], None]`

Registers a function to be called for every barcode.

| Parameter | Type | Description |
|---|---|---|
| `callback` | `Callable[[ScanResult], None]` | Called with each `ScanResult`. Runs on the background reader thread. |

**Returns:** a function with no parameters. Call it to unregister the callback.

Exceptions raised inside the callback are logged and ignored, so they can't stop the
reader thread. Keep callbacks short. See [Threading notes](#8-threading-notes).

```python
stop = s.on_scan(lambda r: print("got", r.text))
...
stop()   # stop receiving callbacks
```

#### `on_disconnect(callback) -> None`

Registers a function to be called if the connection is lost, for example when the USB
cable is unplugged.

| Parameter | Type | Description |
|---|---|---|
| `callback` | `Callable[[Exception], None]` | Called once with the error that ended the connection. Runs on the reader thread. |

After a disconnect, `is_open` is `False`. To reconnect, call `close()` and then `open()`.

---

### 1.4 Configuration

⚠ All functions in this section send commands to the scanner. They are not yet confirmed on
real hardware; see [Hardware status](#gm69-sdk--api-reference).

Unless noted otherwise, every function here can raise:

| Exception | When |
|---|---|
| `ConnectionError` | The scanner isn't open, or the connection was lost. |
| `TimeoutError` | The scanner didn't reply within `timeout` seconds. |
| `CommandError` | The scanner replied but rejected the command. |

Settings changed with `set_*` are lost when the scanner loses power, unless you call
`save_settings()` afterwards.

#### Scan mode

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `set_scan_mode(mode)` | `mode: ScanMode` | `None` | Sets what starts a scan. See [`ScanMode`](#scanmode). |
| `get_scan_mode()` | – | `ScanMode` | Returns the current scan mode. |

```python
s.set_scan_mode(ScanMode.COMMAND)
```

#### Lighting (illumination LED)

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `set_lighting(mode)` | `mode: LightingMode` | `None` | Sets when the illumination light is on. See [`LightingMode`](#lightingmode). |
| `get_lighting()` | – | `LightingMode` | Returns the current lighting mode. |

#### Aiming (aiming light)

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `set_aiming(mode)` | `mode: AimingMode` | `None` | Sets when the aiming light is on. See [`AimingMode`](#aimingmode). |
| `get_aiming()` | – | `AimingMode` | Returns the current aiming mode. |

#### Buzzer and LED

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `set_buzzer(enabled)` | `enabled: bool` | `None` | `True`: beep after a successful read. `False`: silent. |
| `get_buzzer()` | – | `bool` | `True` if the buzzer is enabled. |
| `set_led(enabled)` | `enabled: bool` | `None` | `True`: flash the indicator LED after a successful read. |
| `get_led()` | – | `bool` | `True` if the indicator LED is enabled. |

#### Read timeout

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `set_read_timeout(seconds)` | `seconds: float` | `None` | How long a single scan attempt lasts before the scanner gives up. Range `0`–`25.5`, in steps of `0.1`. `0` means no time limit. |
| `get_read_timeout()` | – | `float` | Current read timeout in seconds. |

**Also raises:** `ValueError` if `seconds` is outside `0`–`25.5`.

#### Actions

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `trigger_scan()` | – | `None` | Starts one scan attempt, like pressing the trigger. Only works in `ScanMode.COMMAND`. The barcode arrives through `read_barcode()` / `on_scan()`. |
| `save_settings()` | – | `None` | Saves the current settings to the scanner's flash memory so they survive a power cycle. |
| `factory_reset()` | – | `None` | Restores the scanner's factory default settings. |

#### All settings at once

#### `get_settings() -> dict`

Reads the common settings and returns them as a dictionary:

| Key | Type | Example |
|---|---|---|
| `"scan_mode"` | `str` | `"command"` (lowercase `ScanMode` name) |
| `"lighting"` | `str` | `"normal"` |
| `"aiming"` | `str` | `"always_on"` |
| `"buzzer"` | `bool` | `True` |
| `"led"` | `bool` | `True` |
| `"read_timeout"` | `float` | `5.0` |

---

### 1.5 Low-level register access

⚠ Not yet confirmed on real hardware.

The scanner's settings are stored in numbered registers ("zone bits" in the GM69 manual).
Use these functions for settings that the SDK doesn't wrap yet. Register addresses
come from the GM69 manual; the ones the SDK uses are in `gm69.protocol.registers`.

| Function | Parameters | Returns | Description |
|---|---|---|---|
| `read_register(address, count=1)` | `address: int` (0x0000–0xFFFF), `count: int` (1–255) | `bytes` | Reads `count` consecutive registers starting at `address`. |
| `write_register(address, data)` | `address: int`, `data: bytes` (1–255 bytes) | `None` | Writes `data` to consecutive registers starting at `address`. |
| `update_bits(address, mask, value)` | `address: int`, `mask: int` (0–255), `value: int` (0–255) | `None` | Changes only the bits set in `mask` and leaves the others unchanged: reads the register, applies `(old & ~mask) \| (value & mask)`, and writes it back only if it changed. |

**Raises:** the same exceptions as [Configuration](#14-configuration), plus `ValueError`
if `data` is empty or longer than 255 bytes.

```python
raw = s.read_register(0x0000)           # b'\xc0'
s.write_register(0x0006, bytes([50]))   # read timeout 5.0 s
s.update_bits(0x0000, 0b0000_0011, 2)   # set the two lowest bits to 10 (continuous mode)
```

---

### 1.6 Attributes

| Attribute | Type | Description |
|---|---|---|
| `timeout` | `float` | Command reply timeout in seconds. Can be changed at any time. |
| `use_crc` | `bool` | Whether commands carry a real CRC. Can be changed at any time. |

---

## 2. ScanResult

`class gm69.ScanResult` *(frozen dataclass)*

One barcode received from the scanner.

| Field / property | Type | Description |
|---|---|---|
| `data` | `bytes` | Raw barcode bytes, without the trailing CR/LF. |
| `timestamp` | `float` | When the barcode was received, as a Unix timestamp (`time.time()`). |
| `text` | `str` *(property)* | `data` decoded as UTF-8. Invalid bytes are replaced with `�`. |

```python
r = s.read_barcode()
r.text        # '6942833782767'
r.data        # b'6942833782767'
r.timestamp   # 1764654498.12
```

---

## 3. Enums

All three are `IntEnum`s, so members compare equal to their numeric value.

### `ScanMode`

What starts a scan.

| Member | Value | Description |
|---|---|---|
| `ScanMode.MANUAL` | `0` | Scans while the scanner's hardware trigger button is pressed. |
| `ScanMode.COMMAND` | `1` | Scans when the app calls `trigger_scan()`. |
| `ScanMode.CONTINUOUS` | `2` | Scans all the time. |
| `ScanMode.SENSING` | `3` | Starts scanning automatically when the scanner detects a change in front of it. |

### `LightingMode`

| Member | Value | Description |
|---|---|---|
| `LightingMode.NORMAL` | `0` | Light is on only while scanning. |
| `LightingMode.ALWAYS_ON` | `1` | Light is always on. |
| `LightingMode.OFF` | `2` | Light is always off. |

### `AimingMode`

| Member | Value | Description |
|---|---|---|
| `AimingMode.NORMAL` | `0` | Aiming light is on only while scanning. |
| `AimingMode.ALWAYS_ON` | `1` | Aiming light is always on. |
| `AimingMode.OFF` | `2` | Aiming light is always off. |

---

## 4. Exceptions

Every SDK error is a subclass of `GM69Error`, so `except GM69Error` catches all of them.

```
GM69Error
├── ConnectionError   port missing, in use, or connection lost
├── TimeoutError      scanner did not reply to a command in time
├── ProtocolError     reply was malformed or had a bad CRC
└── CommandError      scanner replied but rejected the command
```

| Exception | Raised by | Typical cause and fix |
|---|---|---|
| `gm69.ConnectionError` | `open()`, any command | Wrong port name; another program (vendor tool, PuTTY, serial monitor) has the port open; USB unplugged; on Linux, user not in the `dialout` group. |
| `gm69.TimeoutError` | any command | Scanner didn't answer. Possible causes: wrong baud rate (UART adapters only), commands disabled on the scanner, or a different command format. |
| `gm69.ProtocolError` | internal | Corrupted data on the line. The reader logs it and keeps running, so applications rarely see it. |
| `gm69.CommandError` | any command | The scanner rejected the address or value. |

> `gm69.ConnectionError` and `gm69.TimeoutError` are **not** the Python built-ins with the
> same names. Import them from `gm69`, or catch `GM69Error`.

```python
from gm69 import Scanner, GM69Error, TimeoutError

try:
    with Scanner("COM3") as s:
        s.set_buzzer(False)
except TimeoutError:
    print("scanner did not answer")
except GM69Error as e:
    print("scanner problem:", e)
```

---

## 5. Advanced: transports

`from gm69.transport import Transport, SerialTransport, SimulatedGM69`

A transport moves raw bytes. `Scanner` uses `SerialTransport` unless you give it another one.

### `SerialTransport(port, baudrate=9600)`

The default transport. Uses pyserial, with DTR and RTS turned on when the port opens.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `port` | `str` | – | Port name, such as `"COM3"` or `"/dev/ttyACM0"`. |
| `baudrate` | `int` | `9600` | Baud rate. |

### `SimulatedGM69(sim_barcode=b"SIM-0001")`

An in-memory fake scanner for tests and for developing without hardware. It stores
registers, answers commands, and sends `sim_barcode` when `trigger_scan()` is called.

| Parameter / member | Type | Description |
|---|---|---|
| `sim_barcode` | `bytes` | Barcode sent in response to `trigger_scan()`. Can be changed at any time. |
| `inject(raw)` | `raw: bytes` → `None` | Pretends the scanner sent `raw`. Include the terminator for a barcode, for example `sim.inject(b"12345\r\n")`. |
| `registers` | `dict[int, int]` | Current register values, keyed by address. Unset addresses read as `0`. |
| `saved` | `dict[int, int]` | Snapshot of `registers` from the last `save_settings()`. |
| `written` | `list[bytes]` | Every command frame the SDK sent, for assertions in tests. |

Initial state: LED on, buzzer on, lighting and aiming `NORMAL`, scan mode `MANUAL`.

```python
from gm69 import Scanner
from gm69.transport import SimulatedGM69

sim = SimulatedGM69(b"TEST123")
with Scanner(transport=sim) as s:
    s.trigger_scan()
    assert s.read_barcode(2).text == "TEST123"
```

### `Transport` (abstract base class)

Subclass this to support another connection type, such as TCP or Bluetooth.

| Method | Signature | Must do |
|---|---|---|
| `open` | `() -> None` | Open the connection. Raise `gm69.ConnectionError` on failure. |
| `close` | `() -> None` | Close the connection. Must be safe to call more than once. |
| `is_open` | property `-> bool` | Report whether the connection is open. |
| `write` | `(data: bytes) -> None` | Send all of `data`. Raise `gm69.ConnectionError` if the connection is lost. |
| `read` | `(max_bytes: int, timeout: float) -> bytes` | Return up to `max_bytes`. Return `b""` if nothing arrives within `timeout` seconds. Raise `gm69.ConnectionError` if the connection is lost. |

---

## 6. Advanced: protocol

`from gm69.protocol import Command, CmdType, Response, StreamParser, crc16_ccitt, registers`

These modules contain no I/O and are mainly useful for tests and debugging.

| Name | Signature | Description |
|---|---|---|
| `Command.read` | `(address: int, count: int = 1) -> Command` | Builds a read-register command. |
| `Command.write` | `(address: int, data: bytes) -> Command` | Builds a write-register command. |
| `Command.save` | `() -> Command` | Builds a save-to-flash command. |
| `Command.encode` | `(use_crc: bool = True) -> bytes` | Returns the bytes to send, such as `7e 00 07 01 00 00 01 01 41`. |
| `Command.decode` | `(frame: bytes) -> Command` | Parses a command frame. Raises `ProtocolError` if it's invalid. |
| `CmdType` | `IntEnum` | `READ = 0x07`, `WRITE = 0x08`, `SAVE = 0x09`. |
| `Response` | dataclass `(status: int, data: bytes)` | A reply from the scanner. `.ok` is `True` when `status == 0`. `.encode()` returns the frame bytes. |
| `StreamParser` | `(terminators: bytes = b"\r\n")` | Splits incoming bytes into `Response` and `ScanResult` objects. `.feed(chunk)` returns a list of the complete messages so far. `.flush()` returns any pending bytes as a barcode. |
| `crc16_ccitt` | `(data: bytes) -> int` | CRC-16/XMODEM checksum used in command frames. |
| `registers` | module | Register addresses and bit positions used by `Scanner`. If your firmware differs, change them here. |

Frame formats:

```
command : 7E 00 | type | len | addr_hi addr_lo | data[len] | crc_hi crc_lo
reply   : 02 00 | status | len | data[len] | crc_hi crc_lo
barcode : raw bytes + CR and/or LF
```

---

## 7. Logging

The SDK logs through Python's standard `logging` module, under the logger name `gm69`.

| Level | What is logged |
|---|---|
| `DEBUG` | Every byte sent (`TX ...`) and received (`RX ...`), and each parsed message. |
| `WARNING` | Corrupted data that was dropped, and disconnects. |
| `ERROR` | Exceptions raised inside your `on_scan` callbacks. |

To see the raw traffic while troubleshooting:

```python
import logging
logging.basicConfig(level=logging.DEBUG, format="%(name)s %(message)s")
```

---

## 8. Threading notes

- `open()` starts one background reader thread. `close()` stops it.
- All `Scanner` methods are thread-safe. Only one command is sent at a time; other
  threads calling methods wait their turn.
- `on_scan` and `on_disconnect` callbacks run **on the reader thread**:
  - keep them short, because barcodes and command replies aren't processed while a callback runs
  - don't call configuration methods (`set_*`, `get_*`, ...) from inside a callback,
    because they wait for a reply that only the same thread can deliver, so they'll time out
  - to update a GUI (Tkinter, PyQt and similar), pass the result to the GUI thread, for
    example with `queue.Queue`, `root.after()` or a Qt signal
- `read_barcode()` can be called from any thread.
