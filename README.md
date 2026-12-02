# gm69-sdk

Python SDK for the **GM69 barcode scanner** (USB virtual COM / UART).
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## Install

```bash
pip install .            # or: pip install -e .[dev]  (for development)
```

## Usage

```python
from gm69 import Scanner, ScanMode, LightingMode

with Scanner("/dev/ttyACM0") as s:
    s.set_scan_mode(ScanMode.COMMAND)
    s.set_lighting(LightingMode.NORMAL)
    s.set_buzzer(False)
    s.set_read_timeout(5)
    s.save_settings()                     # persist to scanner flash

    s.on_scan(lambda r: print(r.text))    # event style
    s.trigger_scan()

    r = s.read_barcode(timeout=5)         # or blocking style
```

### API

| Method | Purpose |
|---|---|
| `set_scan_mode(ScanMode)` / `get_scan_mode()` | manual, command, continuous, sensing |
| `set_lighting(LightingMode)` / `get_lighting()` | normal, always_on, off |
| `set_aiming(AimingMode)` / `get_aiming()` | normal, always_on, off |
| `set_buzzer(bool)` / `get_buzzer()` | beep on read |
| `set_led(bool)` / `get_led()` | LED on read |
| `set_read_timeout(seconds)` / `get_read_timeout()` | 0–25.5 s, 0 means unlimited |
| `trigger_scan()` | start a read (command mode) |
| `save_settings()` | write current settings to flash |
| `factory_reset()` | restore defaults |
| `get_settings()` | dict snapshot of all of the above |
| `on_scan(cb)` / `read_barcode(timeout)` | receive barcodes |
| `on_disconnect(cb)` | USB unplug notification |
| `read_register()` / `write_register()` / `update_bits()` | raw access for anything not wrapped |

## Layout

```
src/gm69/
  __init__.py            public API
  scanner.py             Scanner class
  enums.py               ScanMode, LightingMode, AimingMode
  exceptions.py          GM69Error hierarchy
  protocol/              frame.py, registers.py, parser.py  (pure, no I/O)
  transport/             serial_transport.py, simulator.py
examples/                configure_scanner.py, listen.py
deploy/99-gm69.rules     optional udev rule for a stable /dev/gm69 name
tests/                   pytest suite (no hardware needed)
```

## Tests

```bash
pytest
```

> **Register map:** addresses in `src/gm69/protocol/registers.py` follow the GM6x
> family manual and published example frames. Check them against the manual for your
> GM69 firmware before production.
