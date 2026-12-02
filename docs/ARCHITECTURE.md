# GM69 SDK – Architecture

## 1. The core problem

A serial port can only be safely owned by **one process**. Today the LVGL C app
owns `/dev/ttyACM0`. If a Python SDK also opens it, the two will steal each
other's bytes. So "Python bridge" really means:

> **A Python daemon (`gm69d`) becomes the only owner of the serial port.**
> Everyone else – the LVGL C app, Python config scripts, test tools – talks to
> the daemon over a local Unix domain socket.

```
 ┌───────────────────────────┐      ┌──────────────────────────┐
 │  LVGL app (C)             │      │ Python scripts / tools   │
 │  libgm69client (.a)       │      │ gm69.RemoteScanner       │
 │  polled from lv_timer     │      │ (same API as Scanner)    │
 └────────────┬──────────────┘      └────────────┬─────────────┘
              │  JSON lines over Unix socket      │
              │  /run/gm69/gm69.sock              │
 ┌────────────▼───────────────────────────────────▼─────────────┐
 │  gm69d  (Python, systemd service)          gm69.bridge       │
 │   • RPC dispatch (rpc.py whitelist)  • scan event broadcast  │
 │   • auto-reconnect on USB unplug     • 1 command in flight   │
 ├──────────────────────────────────────────────────────────────┤
 │  gm69.Scanner      high-level API: set_scan_mode(), ...      │  ← SDK public API
 ├──────────────────────────────────────────────────────────────┤
 │  gm69.protocol     frame.py (encode/CRC) · registers.py      │  ← pure, no I/O
 │                    parser.py (split replies vs barcodes)     │
 ├──────────────────────────────────────────────────────────────┤
 │  gm69.transport    SerialTransport · SimulatedGM69 · (TCP…)  │  ← swappable
 └────────────┬─────────────────────────────────────────────────┘
              │ USB CDC-ACM
         ┌────▼────┐
         │  GM69   │
         └─────────┘
```

## 2. Layers and rules

| Layer | Module | Knows about | Must NOT know about |
|---|---|---|---|
| Transport | `gm69.transport` | bytes, file descriptors | frames, registers |
| Protocol | `gm69.protocol` | frame layout, CRC, register addresses | serial ports, threads |
| Device API | `gm69.Scanner` | protocol + transport interface; threads | sockets, JSON |
| Bridge | `gm69.bridge` | Scanner, JSON, sockets | register addresses |
| Clients | `RemoteScanner`, `clients/c` | JSON wire format | anything below it |

Each layer only calls downward, so:

* new firmware register layout → edit `protocol/registers.py` only;
* new connection type (TCP, RS-485 adapter) → add a `Transport` subclass;
* new feature → add a method to `Scanner` and one line in `bridge/rpc.py`;
  the C side can call it immediately via `gm69_client_call()`.

## 3. Wire protocols

**GM69 serial (host ↔ scanner)** – see `protocol/frame.py`

```
cmd : 7E 00 | type(07 read, 08 write, 09 save) | len | addr(2) | data | CRC16(2)
rsp : 02 00 | status | len | data | CRC16(2)
CRC : CRC-16/XMODEM over everything after the 2-byte header ("AB CD" = skip)
scan: raw barcode bytes + CR/LF (or idle gap)
```

**Bridge (client ↔ gm69d)** – newline-delimited JSON, chosen because it is
debuggable with `socat - UNIX-CONNECT:/run/gm69/gm69.sock` and trivial to parse in C.

```json
{"id":1,"method":"set_scan_mode","params":{"mode":"command"}}
{"id":1,"result":null}
{"id":2,"error":{"code":"TimeoutError","message":"no response to READ 0x0000"}}
{"event":"scan","data":"9555123456789","ts":1764638051.2}
{"event":"status","connected":false}
```

## 4. Threading model

* **Scanner**: one reader thread parses the byte stream and routes
  `Response` → internal queue (unblocks the waiting command),
  `ScanResult` → callbacks + `read_barcode()` queue. Commands are serialised
  by a lock, so it's safe to call from any thread.
* **gm69d**: one thread per client + a supervisor thread that reopens the
  port after unplug.
* **C client**: no threads. `gm69_client_poll()` is non-blocking and is called
  from an `lv_timer`, so callbacks run on the LVGL thread and may touch widgets
  directly (LVGL is not thread-safe – this is why polling is used).

## 5. Why not the alternatives?

| Option | Verdict |
|---|---|
| Embed CPython inside the LVGL binary | GIL + Python threads inside the UI process; a Python crash kills the UI; hard to cross-compile. |
| Python & C both open the serial port | Data races on the tty; broken frames. |
| Python app with LVGL MicroPython bindings | Rewrite of your existing C UI. |
| TCP socket instead of Unix socket | Works, but exposes the scanner to the network; Unix socket + file permissions is safer. Add a TCP transport later if needed. |
| D-Bus | Heavier dependency, more boilerplate on small boards. |

## 6. Where things run

| Component | Location on target | Started by |
|---|---|---|
| `gm69` package + `gm69d` | `pip install .` → `/usr/local/lib/python3*/…`, `/usr/local/bin/gm69d` | systemd `deploy/gm69d.service` |
| Socket | `/run/gm69/gm69.sock` (0660, group `gm69`) | gm69d |
| Stable device name | `/dev/gm69` | udev `deploy/99-gm69.rules` |
| `libgm69client.a` + header | linked into the LVGL app | your CMake/Makefile |
| Provisioning scripts | anywhere, use `RemoteScanner` | developer / factory line |
