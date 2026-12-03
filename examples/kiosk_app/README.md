# YonuKiosk – Python sample app

A touch-screen barcode reader for the GM69, built with Tkinter on the `gm69` SDK.
It is a Python version of the YonuKiosk LVGL app: a code-reader screen plus a settings screen
for the scanner and the display.

## Run it

```bash
pip install pyserial            # or install the SDK: pip install -e ../..
python main.py --port COM3      # Windows
python main.py --port /dev/ttyACM0 --size 1280x800
python main.py --simulate       # no scanner: press F5 to fake a scan
```

| Option | Default | Description |
|---|---|---|
| `--port` | `COM3` / `/dev/ttyACM0` | Scanner serial port |
| `--baud` | saved value (9600) | Override the baud rate |
| `--simulate` | off | Use the built-in simulated scanner |
| `--size` | `800x480` | Window size, e.g. `480x320`, `1920x1080`, `600x1024` |
| `--fullscreen` | off | Fill the screen (kiosk) |
| `--config` | `%APPDATA%\gm69-kiosk\settings.json` or `~/.config/gm69-kiosk/settings.json` | Where display settings are saved |
| `-v` | off | Log every byte sent to and received from the scanner |

On Linux, Tkinter may need installing: `sudo apt install python3-tk`. On Windows it comes with Python.

## What it does

**Code reader screen**
- Shows each scanned code as big as fits (long codes wrap and shrink), the time it was read and
  a countdown bar. A new scan replaces the result at once.
- Touch screen mode (read mode "Touch screen"): tap the card to start reading, tap again to stop.
- Status chip (top right): Scanner ready / No response / Disconnected. Tap it to check again.
  The app notices an unplugged or silent scanner and reconnects by itself.

**Settings screen** (tabs on the left)
- **Scan**: read mode, options for continuous and auto-sense modes, scan timeout, duplicate filter,
  barcode types.
- **Lights**: illumination and aiming light (Auto / On / Off), blinking aimer, good-read light.
- **Sound**: mute all sounds (keeps the other settings), volume, beeps.
- **Display**: preview, 6 themes, text size, how long a result stays on screen.
- **System**: connection details, baud rate (with confirmation), read settings from scanner,
  setup barcodes, factory reset.

The settings screen reads the scanner's current settings when it opens; if that fails it shows the
last saved values. Every change is sent at once and confirmed with a message at the bottom.
While settings are open, scanned codes appear as messages, so you can test changes immediately.

## Code layout

| File | Responsibility |
|---|---|
| `main.py` | Command line options, creates the window |
| `app.py` | Switches between the two screens, receives scanner events every 20 ms |
| `scanner_service.py` | Runs the scanner on a background thread: reconnect, health check, commands |
| `reader_screen.py` | Code reader screen |
| `settings_pages.py` | **What** the settings screen shows, written as data |
| `settings_screen.py` | **How** the settings pages are drawn and how changes are sent |
| `widgets.py` | Touch-friendly widgets: segmented buttons, switch, toast, dialog, scrolling page |
| `theme.py` | Themes, fonts, scaling for screen size |
| `config.py` | Display settings saved as JSON |

### Adding a setting

If the SDK already supports it, add one row to `settings_pages.py`, for example:

```python
Switch("good_read_led", "Good-read light", "Lights up briefly when a code is read"),
```

For a new scanner parameter, first add it to the SDK (see `docs/API.md`, "Adding a setting").

## Testing without a scanner

```bash
python main.py --simulate                         # any OS, F5 = scan
python ../../tools/fake_scanner.py                # Linux/macOS: prints a port like /dev/pts/5
python main.py --port /dev/pts/5                  # then type codes into fake_scanner and press Enter
```

In `fake_scanner`, type `silent` to make the scanner stop answering and `answer` to bring it back.
