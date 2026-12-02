# gm69-sdk

Python SDK + bridge daemon for the **GM69 barcode scanner** (USB virtual COM), with a
dependency-free C client so an **LVGL** app can use it.

```
LVGL app (C) ──┐
               ├── Unix socket (JSON lines) ──► gm69d (Python) ──► /dev/ttyACM0 ──► GM69
Python tools ──┘
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## Layout

```
src/gm69/
  __init__.py            public API (Scanner, RemoteScanner, enums, errors)
  scanner.py             high-level device API
  enums.py               ScanMode, LightingMode, AimingMode
  exceptions.py          GM69Error hierarchy
  protocol/              pure protocol code (no I/O)
    frame.py             command/response encode + CRC16
    registers.py         register map (single source of truth)
    parser.py            splits serial stream into replies / barcodes
  transport/             byte pipes
    serial_transport.py  pyserial
    simulator.py         in-memory GM69 for tests and UI dev
  bridge/
    server.py            gm69d daemon
    rpc.py               methods exposed over the socket
    client.py            RemoteScanner (Python client of gm69d)
clients/c/               libgm69client for the LVGL app (+ examples)
examples/                Python usage scripts
deploy/                  systemd unit + udev rule
tests/                   pytest suite (runs without hardware)
```

## Python usage

```python
from gm69 import Scanner, ScanMode

with Scanner("/dev/ttyACM0") as s:          # or RemoteScanner("/run/gm69/gm69.sock")
    s.set_scan_mode(ScanMode.COMMAND)
    s.set_buzzer(False)
    s.set_read_timeout(5)
    s.save_settings()
    s.on_scan(lambda r: print(r.text))
    s.trigger_scan()
```

## Running the daemon

```bash
pip install .
gm69d --port /dev/ttyACM0 --socket /run/gm69/gm69.sock
gm69d --simulate --socket /tmp/gm69.sock     # no hardware
```

## LVGL / C side

```c
#include "gm69_client.h"
gm69_client_t *c = gm69_client_connect(GM69_DEFAULT_SOCKET);
gm69_client_on_scan(c, on_scan, NULL);
gm69_set_scan_mode(c, "command");
lv_timer_create(timer_cb, 20, NULL);        /* timer_cb calls gm69_client_poll(c) */
```

Full example: `clients/c/examples/lvgl_example.c`. Build: `make -C clients/c`.

## Tests

```bash
pip install -e .[dev] && pytest
```

> **Register map:** addresses in `src/gm69/protocol/registers.py` follow the GM6x
> family manual and published example frames. Check them against the manual for your
> GM69 firmware before production.
