import threading

import pytest

from gm69 import (BaudRate, CommandError, DuplicateFilter, LightMode, ReadMode, Scanner,
                  ScannerSettings, Sensitivity, Symbology, TimeoutError, Volume)
from gm69.protocol import params as P, ssi
from gm69.transport import SimulatedGM69


@pytest.fixture
def sim():
    return SimulatedGM69(sim_barcode=b"TEST123")


@pytest.fixture
def scanner(sim):
    with Scanner(transport=sim, timeout=0.5) as s:
        yield s


def test_set_and_read_back_every_setting(scanner):
    wanted = ScannerSettings(
        read_mode=ReadMode.AUTO_SENSE, duplicate_filter=DuplicateFilter.THREE_SECONDS, scan_timeout=10,
        pause_between_reads=2.0, sensitivity=Sensitivity.LOW, autosense_wait=1.0,
        codes_1d=True, codes_qr=False, codes_datamatrix=False, codes_pdf417=True,
        illumination=LightMode.OFF, aiming=LightMode.ON, aimer_blink=True, good_read_led=False,
        volume=Volume.LOW, good_read_beep=False, power_on_beep=False, mute=True,
        baud_rate=BaudRate.B9600, setup_barcodes=False)
    confirmed = scanner.apply_settings(wanted)
    assert all(confirmed.values())
    assert scanner.read_settings() == wanted


def test_typed_setters_send_expected_params(scanner, sim):
    scanner.set_read_mode(ReadMode.CONTINUOUS)
    scanner.set_symbology(Symbology.QR, False)
    scanner.set_aimer_blink(True)              # inverted: 0 = blink
    assert sim.params[P.READ_MODE] == 0x04
    assert sim.params[P.CODES_QR] == 0
    assert sim.params[P.AIMER_BLINK] == 0


def test_half_second_duplicate_filter_uses_own_param(scanner, sim):
    scanner.set_duplicate_filter(DuplicateFilter.HALF_SECOND)
    assert sim.params[P.DUPLICATE_FILTER_HALF_S] == 0x05


def test_invalid_values_raise(scanner):
    with pytest.raises(ValueError):
        scanner.set_scan_timeout(7)
    with pytest.raises(ValueError):
        scanner.set_pause_between_reads(30)
    with pytest.raises(ValueError):
        scanner.apply("no_such_setting", 1)


def test_unconfirmed_when_scanner_does_not_ack(scanner, sim):
    sim.ack_params = False
    assert scanner.set_mute(True) is False      # sent, not confirmed
    assert sim.params[P.MUTE] == 1


def test_nak_raises(scanner, sim):
    sim._handle = lambda f: sim._reply(ssi.Opcode.CMD_NAK)
    with pytest.raises(CommandError):
        scanner.set_mute(True)


def test_silent_scanner(scanner, sim):
    sim.silent = True
    assert scanner.ping(timeout=0.2) is False
    with pytest.raises(TimeoutError):
        scanner.read_settings(timeout=0.2)


def test_host_mode_decode_produces_scan(scanner):
    got = threading.Event()
    scanner.on_scan(lambda r: got.set())
    scanner.set_read_mode(ReadMode.HOST)
    assert scanner.start_decode() is True
    assert got.wait(2)
    assert scanner.read_barcode(1).text == "TEST123"


def test_scans_and_replies_interleave(scanner, sim):
    sim.scan("BEFORE")
    assert scanner.set_volume(Volume.MEDIUM) is True
    sim.scan("AFTER")
    assert scanner.read_barcode(1).text == "BEFORE"
    assert scanner.read_barcode(1).text == "AFTER"


def test_factory_reset_restores_terminator(scanner, sim):
    scanner.set_mute(True)
    sim.params[P.TERMINATOR] = 0
    scanner.factory_reset()
    assert sim.params[P.MUTE] == 0
    assert sim.params[P.TERMINATOR] == P.TERMINATOR_CR_LF


def test_baud_change_switches_host_side(scanner, sim):
    scanner.set_baud_rate(BaudRate.B115200)
    assert sim.params[P.BAUD_RATE] == 0x0A and sim.baudrate == 115200


def test_disconnect_callback(sim):
    lost = threading.Event()
    s = Scanner(transport=sim).open()
    s.on_disconnect(lambda e: lost.set())
    sim.close()
    assert lost.wait(1) and not s.is_open
