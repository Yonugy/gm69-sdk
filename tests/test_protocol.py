import pytest

from gm69.exceptions import ProtocolError
from gm69.protocol import ScanResult, StreamParser, params as P, ssi
from gm69.protocol.ssi import Frame, Opcode, Param


# Reference frames from the GM69 manual / YonuKiosk C app
def test_decode_commands_match_reference():
    assert ssi.start_decode().hex(" ") == "04 e4 04 00 ff 14"
    assert ssi.stop_decode().hex(" ") == "04 e5 04 00 ff 13"
    assert ssi.ack().hex(" ") == "04 d0 04 00 ff 28"


def test_param_send_layout():
    # [len] C6 04 08 00 [prefix] param value [chk]
    assert ssi.param_send(P.READ_MODE, 0x04).hex(" ")[:20] == "07 c6 04 08 00 8a 04"
    assert ssi.param_send(P.MUTE, 1).hex(" ")[:23] == "08 c6 04 08 00 f2 0c 01"


def test_checksum_is_twos_complement_of_sum():
    frame = ssi.param_send(P.CODES_QR, 0)
    assert (sum(frame[:-2]) + int.from_bytes(frame[-2:], "big")) & 0xFFFF == 0


def test_param_request_layout():
    assert ssi.param_request([P.READ_MODE]).hex(" ") == "05 c7 04 00 8a fe a6"


def test_decode_reply_values():
    raw = ssi.build_frame(Opcode.PARAM_SEND, bytes([0x00, 0x8A, 0x04, 0xF2, 0x0C, 0x01]),
                          source=ssi.SOURCE_SCANNER)
    f = ssi.decode_frame(raw)
    assert f.param_values() == [(Param(0x8A), 0x04), (Param(0x0C, 0xF2), 0x01)]


def test_decode_bad_checksum():
    with pytest.raises(ProtocolError):
        ssi.decode_frame(bytes.fromhex("04 d0 00 00 00 00"))


def test_parser_splits_frames_and_barcodes():
    p = StreamParser()
    ack = ssi.build_frame(Opcode.CMD_ACK, source=0)
    msgs = p.feed(b"4006381333931\r\n" + ack + b"HELLO\r")
    assert isinstance(msgs[0], ScanResult) and msgs[0].text == "4006381333931"
    assert isinstance(msgs[1], Frame) and msgs[1].is_ack
    assert msgs[2].text == "HELLO"


def test_parser_handles_fragmentation():
    p = StreamParser()
    stream = ssi.build_frame(Opcode.CMD_NAK, source=0) + b"ABC\r\n"
    out = []
    for b in stream:
        out += p.feed(bytes([b]))
    assert out[0].is_nak and out[1].text == "ABC"


def test_parser_frame_lookalike_inside_barcode_is_data():
    # a barcode byte followed by an opcode byte, but bad checksum
    msgs = StreamParser().feed(b"\x05\xd0garbage\r\n")
    assert isinstance(msgs[0], ScanResult)


def test_parser_idle_flush():
    p = StreamParser()
    assert p.feed(b"NOSUFFIX") == []
    assert p.flush()[0].text == "NOSUFFIX"
