# YonuKiosk – Python proof of concept

A touch-screen barcode reader for the GM69, built with Tkinter on the `gm69` SDK.
It copies the YonuKiosk LVGL app: a code-reader screen plus a settings screen for the scanner.
Everything is in one file, `kiosk.py`, so it is easy to read and change.

## Run it

```bash
python kiosk.py               # uses the scanner on COM3
python kiosk.py --simulate    # no scanner needed: press F5 to fake a scan
```

To use another port, change `PORT` at the top of `kiosk.py`, or set `GM69_PORT`:

```bash
set GM69_PORT=COM5                        # Windows (cmd)
GM69_PORT=/dev/ttyACM0 python kiosk.py    # Linux
```

`kiosk.py` uses the SDK from this repo (`../../src`), so you only need `pip install pyserial`.
On Linux, Tkinter may also need `sudo apt install python3-tk`; on Windows it comes with Python.

## What it does

**Code reader screen**
- Shows each scanned code in big text, with the time it was read. After 4 seconds it goes back
  to "Scan a barcode".
- Read mode "Touch screen": tap the card to start reading.
- Status at the top right: Scanner ready / No response / Disconnected. The app reconnects by itself
  every 3 seconds.

**Settings screen** (tabs)
- **Scan**: read mode, ignore repeats, give up after, pause between reads, sensitivity.
- **Barcodes**: 1D codes, QR, Data Matrix, PDF417 on/off.
- **Lights**: illumination, aiming light, blinking aimer, good-read light.
- **Sound**: mute, volume, beeps.
- **System**: setup barcodes, read settings from scanner, factory reset.

The screen reads the scanner's current settings when it opens. Every change is sent at once and
confirmed with a message at the bottom. Scans that arrive while settings are open are shown as a
message, so you can test a change straight away.

## Changing it

- Colours, fonts, window size and how long a result stays: constants at the top of `kiosk.py`.
- Adding a setting the SDK already supports: add one line to `SETTINGS_TABS`, for example
  `("Good-read light", "good_read_led", ON_OFF),`. The second item is the field name in
  `ScannerSettings` (see `docs/API.md`).

## Testing without a scanner

```bash
python kiosk.py --simulate                           # any OS, F5 = scan
python ../../tools/fake_scanner.py                   # Linux/macOS: prints a port like /dev/pts/5
GM69_PORT=/dev/pts/5 python kiosk.py                 # then type codes into fake_scanner, press Enter
```
