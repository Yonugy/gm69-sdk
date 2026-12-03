"""YonuKiosk proof of concept: a barcode reader screen and a scanner settings screen.

    python kiosk.py               # uses the scanner on PORT below
    python kiosk.py --simulate    # no scanner needed: press F5 to fake a scan

Everything is in this one file on purpose. Change the constants below to suit.
"""
import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))  # use the SDK in this repo
from gm69 import (DuplicateFilter, GM69Error, LightMode, ReadMode, Scanner,  # noqa: E402
                  ScannerSettings, Sensitivity, Volume)
from gm69.transport import SimulatedGM69  # noqa: E402

# ------------------------------------------------------------------ things you may change
PORT = os.environ.get("GM69_PORT", "COM3")   # on Linux e.g. "/dev/ttyACM0"
SIMULATE = "--simulate" in sys.argv
WINDOW_SIZE = "800x480"
RESULT_SECONDS = 4                 # how long a scanned code stays on screen

BG, CARD, TEXT, MUTED = "#1E1E2E", "#2A2B3D", "#CDD6F4", "#8A8FA8"
BLUE, GREEN, AMBER, RED = "#3B5BDB", "#A6E3A1", "#F9E2AF", "#F38BA8"
FONT = "Segoe UI"

# ------------------------------------------------------------------ what the settings screen shows
# Each tab is a list of rows: (label, name of the ScannerSettings field, [(button text, value), ...])
ON_OFF = [("On", True), ("Off", False)]
AUTO_ON_OFF = [("Auto", LightMode.AUTO), ("On", LightMode.ON), ("Off", LightMode.OFF)]

SETTINGS_TABS = {
    "Scan": [
        ("Read mode", "read_mode", [("Trigger", ReadMode.TRIGGER), ("Hold", ReadMode.HOLD),
                                    ("Continuous", ReadMode.CONTINUOUS), ("Auto-sense", ReadMode.AUTO_SENSE),
                                    ("Touch screen", ReadMode.HOST)]),
        ("Ignore repeats", "duplicate_filter", [("Off", DuplicateFilter.OFF), ("1 s", DuplicateFilter.ONE_SECOND),
                                                ("3 s", DuplicateFilter.THREE_SECONDS),
                                                ("5 s", DuplicateFilter.FIVE_SECONDS), ("Once", DuplicateFilter.ONCE)]),
        ("Give up after", "scan_timeout", [("3 s", 3), ("5 s", 5), ("10 s", 10), ("20 s", 20), ("Never", 0)]),
        ("Pause between reads\n(continuous mode)", "pause_between_reads",
         [("0 s", 0.0), ("0.5 s", 0.5), ("1 s", 1.0), ("2 s", 2.0), ("3 s", 3.0)]),
        ("Sensitivity\n(auto-sense mode)", "sensitivity",
         [("High", Sensitivity.HIGH), ("Medium", Sensitivity.MEDIUM), ("Low", Sensitivity.LOW)]),
    ],
    "Barcodes": [
        ("1D barcodes", "codes_1d", ON_OFF),
        ("QR Code", "codes_qr", ON_OFF),
        ("Data Matrix", "codes_datamatrix", ON_OFF),
        ("PDF417", "codes_pdf417", ON_OFF),
    ],
    "Lights": [
        ("Illumination", "illumination", AUTO_ON_OFF),
        ("Aiming light", "aiming", AUTO_ON_OFF),
        ("Blink aiming light", "aimer_blink", ON_OFF),
        ("Good-read light", "good_read_led", ON_OFF),
    ],
    "Sound": [
        ("Mute all sounds", "mute", ON_OFF),
        ("Volume", "volume", [("Low", Volume.LOW), ("Medium", Volume.MEDIUM), ("High", Volume.HIGH)]),
        ("Beep on good read", "good_read_beep", ON_OFF),
        ("Beep at power-on", "power_on_beep", ON_OFF),
    ],
    "System": [
        ("Setup barcodes", "setup_barcodes", ON_OFF),
    ],
}


class KioskApp:
    def __init__(self, root):
        self.root = root
        self.scanner = None
        self.simulator = SimulatedGM69() if SIMULATE else None
        self.ui_jobs = queue.Queue()          # work that background threads hand to the UI thread
        self.hide_job = None
        self.toast_job = None
        self.settings_open = False
        self.status_labels = []
        self.choices = {}                     # settings field name -> tk.StringVar with the selected button text

        root.title("YonuKiosk")
        root.geometry(WINDOW_SIZE)
        root.configure(bg=BG)
        root.grid_rowconfigure(0, weight=1)
        root.grid_columnconfigure(0, weight=1)

        self.reader = self.build_reader_screen()
        self.settings = self.build_settings_screen()
        self.toast_label = tk.Label(root, bg="#45475A", fg=TEXT, font=(FONT, 13), padx=16, pady=8)
        self.reader.tkraise()

        if self.simulator:
            root.bind("<F5>", lambda e: self.simulator.scan(f"SIM-{int(time.time()) % 100000:05d}"))
        self.run_in_background(self.connect)
        self.process_ui_jobs()

    # ============================================================== threads
    # The serial port is slow, so scanner calls run on background threads.
    # tkinter may only be used from the main thread, so results come back through a queue.

    def run_in_background(self, work, when_done=None):
        def thread():
            try:
                result, error = work(), None
            except Exception as e:
                result, error = None, e
            if when_done:
                self.on_ui_thread(when_done, result, error)
        threading.Thread(target=thread, daemon=True).start()

    def on_ui_thread(self, function, *args):
        self.ui_jobs.put((function, args))

    def process_ui_jobs(self):
        while not self.ui_jobs.empty():
            function, args = self.ui_jobs.get()
            function(*args)
        self.root.after(50, self.process_ui_jobs)

    # ============================================================== scanner connection

    def connect(self):
        """Background thread: try to open the scanner every 3 seconds until it works."""
        self.on_ui_thread(self.set_status, "Connecting…", AMBER)
        while True:
            try:
                scanner = Scanner(PORT, transport=self.simulator).open()
                break
            except GM69Error:
                self.on_ui_thread(self.set_status, "Disconnected", RED)
                time.sleep(3)
        scanner.on_scan(lambda result: self.on_ui_thread(self.got_scan, result))
        scanner.on_disconnect(lambda error: self.on_ui_thread(self.lost_connection))
        self.scanner = scanner
        self.read_settings_from_scanner()

    def lost_connection(self):
        self.scanner = None
        self.set_status("Disconnected", RED)
        self.run_in_background(self.connect)

    def read_settings_from_scanner(self):
        def done(settings, error):
            if error:
                self.set_status("No response", RED)
                self.toast("Couldn't read the scanner's settings")
            else:
                self.set_status("Scanner ready", GREEN)
                self.show_settings(settings)
        self.run_in_background(lambda: self.scanner.read_settings(), done)

    def set_status(self, text, colour):
        for label in self.status_labels:
            label.configure(text="● " + text, fg=colour)

    # ============================================================== reader screen

    def build_reader_screen(self):
        screen = tk.Frame(self.root, bg=BG)
        screen.grid(row=0, column=0, sticky="nsew")

        top = tk.Frame(screen, bg=BG)
        top.pack(fill="x", padx=12, pady=10)
        self.button(top, "⚙ Settings", self.open_settings).pack(side="left")
        tk.Label(top, text="YonuKiosk Barcode Scanner", bg=BG, fg=TEXT, font=(FONT, 16)).pack(side="left", padx=12)
        self.status_labels.append(tk.Label(top, bg=BG, font=(FONT, 13)))
        self.status_labels[-1].pack(side="right")

        self.card = tk.Frame(screen, bg=CARD, highlightthickness=3, highlightbackground=BLUE)
        self.card.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.caption = tk.Label(self.card, bg=CARD, font=(FONT, 13))
        self.code = tk.Label(self.card, bg=CARD, wraplength=740)
        self.detail = tk.Label(self.card, bg=CARD, fg=MUTED, font=(FONT, 13))
        for label in (self.caption, self.code, self.detail):
            label.pack()
        self.caption.pack_configure(pady=(130, 0))
        for widget in (self.card, self.caption, self.code, self.detail):
            widget.bind("<Button-1>", lambda e: self.card_tapped())

        self.show_ready()
        return screen

    def show_ready(self):
        touch = self.choices.get("read_mode") and self.choices["read_mode"].get() == "Touch screen"
        self.card.configure(highlightbackground=BLUE)
        self.caption.configure(text="READY", fg=BLUE)
        self.code.configure(text="Tap here to scan" if touch else "Scan a barcode", fg=MUTED, font=(FONT, 28))
        self.detail.configure(text="")

    def got_scan(self, result):
        if self.settings_open:
            self.toast("Scanned: " + result.text)       # on the settings screen: just show a message
            return
        size = 64 if len(result.text) <= 14 else 40 if len(result.text) <= 30 else 24
        self.card.configure(highlightbackground=GREEN)
        self.caption.configure(text="SCANNED CODE", fg=GREEN)
        self.code.configure(text=result.text, fg=TEXT, font=(FONT, size))
        self.detail.configure(text="Read at " + time.strftime("%H:%M:%S"))
        self.show_ready_after(RESULT_SECONDS)

    def card_tapped(self):
        """Touch screen mode: tap the card to make the scanner read once."""
        if self.scanner and self.choices["read_mode"].get() == "Touch screen":
            self.caption.configure(text="SCANNING…", fg=AMBER)
            self.code.configure(text="Hold the code in front of the scanner", fg=TEXT, font=(FONT, 24))
            self.card.configure(highlightbackground=AMBER)
            self.run_in_background(self.scanner.start_decode)
            self.show_ready_after(5)

    def show_ready_after(self, seconds):
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(seconds * 1000, self.show_ready)

    # ============================================================== settings screen

    def build_settings_screen(self):
        screen = tk.Frame(self.root, bg=BG)
        screen.grid(row=0, column=0, sticky="nsew")

        top = tk.Frame(screen, bg=BG)
        top.pack(fill="x", padx=12, pady=10)
        self.button(top, "‹ Back", self.close_settings).pack(side="left")
        tk.Label(top, text="Settings", bg=BG, fg=TEXT, font=(FONT, 18)).pack(side="left", padx=12)
        self.status_labels.append(tk.Label(top, bg=BG, font=(FONT, 13)))
        self.status_labels[-1].pack(side="right")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=CARD, foreground=TEXT, padding=(18, 10), font=(FONT, 13))
        style.map("TNotebook.Tab", background=[("selected", BLUE)], foreground=[("selected", "white")])
        tabs = ttk.Notebook(screen)
        tabs.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        for tab_name, rows in SETTINGS_TABS.items():
            page = tk.Frame(tabs, bg=CARD, padx=16, pady=12)
            tabs.add(page, text=tab_name)
            for row, (label, name, options) in enumerate(rows):
                self.add_setting_row(page, row, label, name, options)

        system = tabs.nametowidget(tabs.tabs()[-1])
        buttons = tk.Frame(system, bg=CARD)
        buttons.grid(row=10, column=0, columnspan=2, sticky="w", pady=20)
        self.button(buttons, "Read settings from scanner", self.read_settings_from_scanner).pack(side="left")
        self.button(buttons, "Factory reset", self.factory_reset, colour="#C0392B").pack(side="left", padx=12)
        return screen

    def add_setting_row(self, page, row, label, name, options):
        tk.Label(page, text=label, bg=CARD, fg=TEXT, font=(FONT, 13), justify="left", anchor="w") \
            .grid(row=row, column=0, sticky="w", pady=6, padx=(0, 16))
        choice = tk.StringVar(value="")
        self.choices[name] = choice
        buttons = tk.Frame(page, bg=CARD)
        buttons.grid(row=row, column=1, sticky="w")
        for text, value in options:
            tk.Radiobutton(buttons, text=text, value=text, variable=choice, indicatoron=False,
                           padx=12, pady=8, font=(FONT, 12), bg="#313244", fg=TEXT, selectcolor=BLUE,
                           activebackground="#45475A", activeforeground=TEXT, relief="flat", bd=0,
                           command=lambda v=value, t=text: self.change_setting(label, name, v, t)) \
                .pack(side="left", padx=2)

    def show_settings(self, settings: ScannerSettings):
        """Select the buttons that match the scanner's current settings."""
        for rows in SETTINGS_TABS.values():
            for label, name, options in rows:
                value = getattr(settings, name)
                for text, option_value in options:
                    if option_value == value:
                        self.choices[name].set(text)

    def change_setting(self, label, name, value, text):
        if not self.scanner:
            self.toast("Scanner not connected")
            return
        message = label.split("\n")[0] + ": " + text

        def done(confirmed, error):
            if error:
                self.toast(f"Couldn't change it: {error}")
            elif confirmed:
                self.toast(message)
            else:
                self.toast(message + " (sent, not confirmed)")
        self.run_in_background(lambda: self.scanner.apply(name, value), done)

    def factory_reset(self):
        if self.scanner and messagebox.askyesno("Factory reset", "Put all scanner settings back to factory values?"):
            def done(confirmed, error):
                self.toast(f"Factory reset failed: {error}" if error else "Scanner reset to factory settings")
                self.read_settings_from_scanner()
            self.run_in_background(self.scanner.factory_reset, done)

    def open_settings(self):
        self.settings_open = True
        self.settings.tkraise()
        if self.scanner:
            self.read_settings_from_scanner()   # show the scanner's real settings

    def close_settings(self):
        self.settings_open = False
        self.show_ready()
        self.reader.tkraise()

    # ============================================================== small helpers

    def button(self, parent, text, command, colour="#313244"):
        return tk.Button(parent, text=text, command=command, bg=colour, fg=TEXT, activebackground="#45475A",
                         activeforeground=TEXT, font=(FONT, 13), relief="flat", bd=0, padx=14, pady=8)

    def toast(self, text):
        """Show a short message at the bottom of the window for 2.5 seconds."""
        self.toast_label.configure(text=text)
        self.toast_label.place(relx=0.5, rely=1.0, y=-16, anchor="s")
        self.toast_label.lift()
        if self.toast_job:
            self.root.after_cancel(self.toast_job)
        self.toast_job = self.root.after(2500, self.toast_label.place_forget)


if __name__ == "__main__":
    root = tk.Tk()
    KioskApp(root)
    root.mainloop()
