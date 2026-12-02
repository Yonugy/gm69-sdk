import pytest

from gm69.exceptions import ProtocolError
from gm69.protocol import Command, Response, ScanResult, StreamParser, crc16_ccitt


# Reference frames published for the GM6x module family
@pytest.mark.parametrize("cmd,expected", [
    (Command.save(), "7e 00 09 01 00 00 00 de c8"),
    (Command.read(0x000A, 1), "7e 00 07 01 00 0a 01 ee 8a"),
    (Command.write(0x00D9, b"\x50"), "7e 00 08 01 00 d9 50 81 d3"),
])
def test_encode_matches_reference(cmd, expected):
    assert cmd.encode().hex(" ") == expected


def test_encode_without_crc():
    assert Command.write(0x0002, b"\x01").encode(use_crc=False).hex(" ") == "7e 00 08 01 00 02 01 ab cd"


def test_ok_response_reference():
    assert Response(0, b"\x00").encode().hex(" ") == "02 00 00 01 00 33 31"


def test_command_roundtrip():
    c = Command.write(0x0000, b"\x12\x34")
    assert Command.decode(c.encode()) == c


def test_parser_splits_responses_and_barcodes():
    p = StreamParser()
    stream = b"HELLO\r\n" + Response(0, b"\x42").encode() + b"WORLD\r"
    msgs = p.feed(stream)
    assert [type(m) for m in msgs] == [ScanResult, Response, ScanResult]
    assert msgs[0].text == "HELLO" and msgs[1].data == b"\x42" and msgs[2].text == "WORLD"


def test_parser_handles_fragmentation():
    p = StreamParser()
    frame = Response(0, b"\x01\x02").encode() + b"ABC\n"
    out = []
    for b in frame:
        out += p.feed(bytes([b]))
    assert isinstance(out[0], Response) and out[0].data == b"\x01\x02"
    assert out[1].text == "ABC"


def test_parser_idle_flush_for_no_suffix_barcodes():
    p = StreamParser()
    assert p.feed(b"NOSUFFIX") == []
    assert p.flush()[0].text == "NOSUFFIX"


def test_parser_bad_crc():
    with pytest.raises(ProtocolError):
        StreamParser().feed(b"\x02\x00\x00\x01\x00\xff\xff")


def test_crc_known_value():
    assert crc16_ccitt(b"123456789") == 0x31C3  # CRC-16/XMODEM check value
