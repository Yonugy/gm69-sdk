import threading

import pytest

from gm69 import AimingMode, LightingMode, ScanMode, Scanner, TimeoutError
from gm69.protocol import registers as R
from gm69.transport import SimulatedGM69


@pytest.fixture
def sim():
    return SimulatedGM69(sim_barcode=b"TEST123")


@pytest.fixture
def scanner(sim):
    with Scanner(transport=sim, timeout=0.5) as s:
        yield s


def test_scan_mode_roundtrip(scanner, sim):
    scanner.set_scan_mode(ScanMode.CONTINUOUS)
    assert scanner.get_scan_mode() is ScanMode.CONTINUOUS
    assert sim.registers[R.REG_FLAGS] & 0b11 == 2


def test_bit_fields_do_not_clobber_each_other(scanner):
    scanner.set_scan_mode(ScanMode.COMMAND)
    scanner.set_lighting(LightingMode.OFF)
    scanner.set_aiming(AimingMode.ALWAYS_ON)
    scanner.set_buzzer(False)
    s = scanner.get_settings()
    assert s["scan_mode"] == "command" and s["lighting"] == "off"
    assert s["aiming"] == "always_on" and s["buzzer"] is False and s["led"] is True


def test_trigger_produces_scan_event(scanner):
    got = threading.Event()
    seen = []
    scanner.on_scan(lambda r: (seen.append(r.text), got.set()))
    scanner.set_scan_mode(ScanMode.COMMAND)
    scanner.trigger_scan()
    assert got.wait(1.0)
    assert seen == ["TEST123"]
    assert scanner.read_barcode(timeout=1.0).text == "TEST123"


def test_save_persists(scanner, sim):
    scanner.set_buzzer(False)
    scanner.save_settings()
    assert sim.saved[R.REG_FLAGS] & (1 << R.FLAG_BUZZER_BIT) == 0


def test_read_timeout_setting(scanner):
    scanner.set_read_timeout(3.5)
    assert scanner.get_read_timeout() == 3.5
    with pytest.raises(ValueError):
        scanner.set_read_timeout(30)


def test_timeout_when_scanner_silent(sim):
    sim.write = lambda data: None  # swallow commands
    with Scanner(transport=sim, timeout=0.2) as s:
        with pytest.raises(TimeoutError):
            s.get_scan_mode()
