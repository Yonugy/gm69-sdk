# gm69-sdk

Python SDK for the **GM69 barcode scanner** (serial / USB virtual COM, Zebra SSI protocol).
See [docs/API.md](docs/API.md) for the full API reference and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## Setting up the SDK in a new Python app

Requirements: Linux, Python 3.8+, `git`, and a GM69 connected over USB.

### 1. Create the project and a virtual environment

```bash
mkdir my-scanner-app && cd my-scanner-app
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install the SDK

Install straight from GitHub (this also installs `pyserial`):

```bash
pip install "gm69 @ git+https://github.com/Yonugy/gm69-sdk.git@main"
```

To pin it so the rest of your team gets the same version, add this line to your app's `requirements.txt`:

```
gm69 @ git+https://github.com/Yonugy/gm69-sdk.git@main
```

Then anyone can install it with `pip install -r requirements.txt`. Replace `@main` with a
tag or commit hash if you want a fixed version.

*Working on the SDK at the same time?* Clone it next to your app and install it in
editable mode instead, so changes to the SDK apply immediately:

```bash
git clone https://github.com/Yonugy/gm69-sdk.git ../gm69-sdk
pip install -e ../gm69-sdk
```

#### Installing from a local copy (no git, no GitHub access)

Use this when the PC has no `git`, can't reach GitHub, or you got the SDK as a ZIP file or on a
USB drive. Run every command below with your app's virtual environment active.

**Option A – from the SDK folder.** Copy or unzip the SDK folder anywhere on the PC (it is the
folder that holds `pyproject.toml`). Then point `pip` at that folder:

```bash
pip install C:\path\to\gm69-sdk        # Windows
pip install ~/Downloads/gm69-sdk       # Linux
```

This copies the SDK into your virtual environment, so you can delete or move the folder
afterwards. Add `-e` (`pip install -e C:\path\to\gm69-sdk`) to link to the folder instead, so
changes you make to the SDK apply straight away. With `-e`, keep the folder where it is.

**Option B – from a single wheel file (`.whl`).** This is easier to hand out than a whole folder.
On a PC that has the SDK folder, build the wheel once:

```bash
pip install build
python -m build --wheel C:\path\to\gm69-sdk
```

This makes `C:\path\to\gm69-sdk\dist\gm69-0.2.0-py3-none-any.whl`. Copy that file to the other PC
and install it:

```bash
pip install gm69-0.2.0-py3-none-any.whl
```

**PC with no internet at all?** Options A and B still download `pyserial` from the internet.
On a PC that *is* online, put both wheels in one folder:

```bash
mkdir packages
copy C:\path\to\gm69-sdk\dist\gm69-0.2.0-py3-none-any.whl packages\     # Linux: cp
pip download pyserial -d packages
```

Copy the `packages` folder to the offline PC and install from it only:

```bash
pip install --no-index --find-links packages gm69
```

**In `requirements.txt`**, a local copy is written as a path. Use a path relative to the folder
you run `pip` from, or a full path:

```
./packages/gm69-0.2.0-py3-none-any.whl
```

To check that it worked: `python -c "import gm69; print(gm69.__version__)"` should print `0.2.0`.

### 3. Prepare the scanner and the serial port (one time per machine)

1. **Put the GM69 in USB virtual COM mode.** Out of the box it may act as a USB keyboard.
   Scan the "USB virtual COM" setup barcode from the GM69 manual.
2. **Find the port:** plug it in and run `ls /dev/ttyACM*` (usually `/dev/ttyACM0`).
3. **Allow your user to open it:** run `sudo usermod -aG dialout $USER`, then log out and back in.
4. **If commands time out**, ModemManager may be holding the port:
   `sudo systemctl stop ModemManager` (or uninstall it).
5. *Optional:* get a stable `/dev/gm69` name that doesn't change between reboots by
   copying `deploy/99-gm69.rules` from this repo to `/etc/udev/rules.d/`, filling in your
   scanner's vendor and product IDs, then running `sudo udevadm control --reload && sudo udevadm trigger`.

### 4. Check that the SDK can talk to the scanner

```bash
python -c "from gm69 import Scanner; s = Scanner('/dev/ttyACM0').open(); print(s.get_settings()); s.close()"
```

You should see a dict such as `{'scan_mode': 'manual', 'lighting': 'normal', ...}`.

### 5. Write your app

Create `app.py`:

```python
import os
from gm69 import Scanner, ReadMode, GM69Error

PORT = os.environ.get("GM69_PORT", "/dev/ttyACM0")   # "COM3" on Windows


def main():
    try:
        with Scanner(PORT) as scanner:
            scanner.set_read_mode(ReadMode.CONTINUOUS)
            print("Scan barcodes (Ctrl+C to quit)...")
            while True:
                result = scanner.read_barcode(timeout=1)
                if result:
                    print("Barcode:", result.text)
    except GM69Error as e:
        print("Scanner error:", e)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
```

Run it with `python app.py`.

For a complete touch-screen app (code reader + settings screen), see
[`examples/kiosk_app/`](examples/kiosk_app/README.md).

### 6. Test your app without the scanner

`SimulatedGM69` behaves like a GM69, so you can run your app's tests on any machine,
including CI. Pass it to `Scanner` in place of the port:

```python
# test_app.py   (pip install pytest, then run: pytest)
from gm69 import Scanner, ReadMode
from gm69.transport import SimulatedGM69


def test_scan():
    sim = SimulatedGM69(b"9555123456789")      # barcode sent after start_decode()
    with Scanner(transport=sim) as scanner:
        scanner.set_read_mode(ReadMode.HOST)
        scanner.start_decode()
        assert scanner.read_barcode(timeout=2).text == "9555123456789"

        sim.scan("ANOTHER123")                  # simulate a scan
        assert scanner.read_barcode(timeout=2).text == "ANOTHER123"
```

To make your own code easy to test this way, have it accept a `Scanner` object
instead of creating one from a hard-coded port.

## Usage

```python
from gm69 import Scanner, ReadMode, LightMode, Volume, Symbology

with Scanner("/dev/ttyACM0") as s:          # "COM3" on Windows
    print(s.read_settings().known())        # the scanner's current settings

    s.set_read_mode(ReadMode.CONTINUOUS)    # every change is permanent
    s.set_aiming(LightMode.ON)
    s.set_volume(Volume.LOW)
    s.set_symbology(Symbology.QR, False)

    s.on_scan(lambda r: print(r.text))      # event style
    r = s.read_barcode(timeout=5)           # or blocking style
```

### API

Summary below; full parameter types and descriptions are in [docs/API.md](docs/API.md).

| Method | Purpose |
|---|---|
| `read_settings()` | all current settings as a `ScannerSettings` |
| `set_read_mode(ReadMode)` | trigger, hold, continuous, auto-sense, host (touch screen) |
| `set_duplicate_filter(DuplicateFilter)` | ignore repeats of the same code for a while |
| `set_scan_timeout(seconds)` | 3, 5, 10, 20 s, or 0 = never |
| `set_pause_between_reads(s)` / `set_sensitivity()` / `set_autosense_wait(s)` | options per read mode |
| `set_symbology(Symbology, bool)` | 1D, QR, Data Matrix, PDF417 on/off |
| `set_illumination(LightMode)` / `set_aiming(LightMode)` | auto, on, off |
| `set_aimer_blink(bool)` / `set_good_read_led(bool)` | |
| `set_volume(Volume)` / `set_good_read_beep(bool)` / `set_power_on_beep(bool)` / `set_mute(bool)` | sound |
| `set_baud_rate(BaudRate)` / `set_setup_barcodes(bool)` / `factory_reset()` | system |
| `start_decode()` / `stop_decode()` | read on demand (host mode) |
| `ping()` | is the scanner answering? |
| `on_scan(cb)` / `read_barcode(timeout)` / `on_disconnect(cb)` | events |
| `apply(name, value)` / `send_param()` / `request_params()` | generic and raw SSI access |

Every `set_*` returns `True` when the scanner acknowledged the change and `False` when it was sent
but not confirmed. A rejected change raises `CommandError`.

## Layout

```
src/gm69/
  __init__.py            public API
  scanner.py             Scanner class
  settings.py            ScannerSettings + table mapping each setting to its SSI parameter
  enums.py               ReadMode, LightMode, Volume, Sensitivity, DuplicateFilter, BaudRate, Symbology
  exceptions.py          GM69Error hierarchy
  protocol/              ssi.py (framing), params.py (parameter numbers), parser.py  (pure, no I/O)
  transport/             serial_transport.py, simulator.py
examples/
  kiosk_app/kiosk.py     Tkinter touch-screen app (one file): code reader + settings screen
  configure_scanner.py, listen.py
tools/fake_scanner.py    fake GM69 on a pseudo-terminal, for testing without hardware
deploy/99-gm69.rules     optional udev rule for a stable /dev/gm69 name
tests/                   pytest suite (no hardware needed)
```

## Developing the SDK itself

```bash
git clone https://github.com/Yonugy/gm69-sdk.git && cd gm69-sdk
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
pytest
```

> **Protocol:** the GM69 uses Zebra SSI. Parameter numbers in `src/gm69/protocol/params.py`
> come from the GM69 manual, Appendix 6, and every frame matches the YonuKiosk C app
> byte for byte. Settings commands have not yet been tested from Python on a real GM69.
