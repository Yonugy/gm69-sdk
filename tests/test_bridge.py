import os
import threading
import time

import pytest

from gm69 import RemoteScanner, ScanMode, Scanner
from gm69.bridge.server import Bridge
from gm69.transport import SimulatedGM69


@pytest.fixture
def bridge(tmp_path):
    sock = str(tmp_path / "gm69.sock")
    b = Bridge(Scanner(transport=SimulatedGM69(b"BRIDGED")), sock, reconnect_interval=0.05)
    t = threading.Thread(target=b.serve_forever, daemon=True)
    t.start()
    for _ in range(100):
        if os.path.exists(sock) and b.scanner.is_open:
            break
        time.sleep(0.02)
    yield sock
    b.shutdown()
    t.join(2)


def test_remote_config_and_scan_broadcast(bridge):
    with RemoteScanner(bridge) as a, RemoteScanner(bridge) as b:
        assert a.ping() == "pong"
        a.set_scan_mode(ScanMode.COMMAND)
        assert b.get_scan_mode() is ScanMode.COMMAND
        a.set_buzzer(False)
        assert b.get_settings()["buzzer"] is False
        a.trigger_scan()
        assert a.read_barcode(1.0).text == "BRIDGED"
        assert b.read_barcode(1.0).text == "BRIDGED"  # every client gets events
        assert a.read_register(0x0000, 1) == bytes([b.read_register(0x0000)[0]])


def test_remote_errors(bridge):
    with RemoteScanner(bridge) as r:
        with pytest.raises(Exception):
            r.call("no_such_method")
        with pytest.raises(Exception):
            r.call("set_scan_mode", mode="bogus")
