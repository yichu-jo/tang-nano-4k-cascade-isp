"""Unit tests for host UART v2/v1 telemetry parsers and incremental CSV reader."""

from __future__ import annotations

import sys
from pathlib import Path

HOST_DIR = Path(__file__).resolve().parent.parent / "prj" / "m3_live" / "host"
sys.path.insert(0, str(HOST_DIR))

from uart_curve import read_new  # noqa: E402
from uart_record import (  # noqa: E402
    bcd,
    calc_seq_drops,
    crc8_smbus,
    decode_faults,
    take_packet_v1,
    take_packet_v2,
)


def _build_v2(mode: int, freeze: int, split: int, fps_bcd: int, peak: int, thr: int, fault: int, seq: int) -> bytes:
    flag = ((mode & 0xF) << 4) | ((split & 1) << 1) | (freeze & 1)
    hdr = bytes([0x5A, flag, fps_bcd, peak, thr, fault, seq])
    return hdr + bytes([crc8_smbus(hdr)])


def _build_v1(mode: int, freeze: int, split: int, fps_bcd: int, peak: int, thr: int) -> bytes:
    flag = ((mode & 0xF) << 4) | ((split & 1) << 1) | (freeze & 1)
    hdr = bytes([0xA5, flag, fps_bcd, peak, thr])
    x = 0
    for b in hdr:
        x ^= b
    return hdr + bytes([x])


def test_crc8_standard_vector() -> None:
    assert crc8_smbus(b"123456789") == 0xF4
    assert crc8_smbus(b"\x00") == 0x00
    assert crc8_smbus(b"\xff") == 0xF3


def test_v2_parser_resync_and_bad_crc() -> None:
    p1 = _build_v2(7, 0, 1, 0x60, 128, 76, 0x03, 10)
    corrupt = bytearray(_build_v2(7, 0, 1, 0x60, 128, 76, 0x00, 11))
    corrupt[3] ^= 0x01  # 1-bit flip
    p2 = _build_v2(11, 1, 0, 0x61, 42, 99, 0x00, 12)

    buf = bytearray(b"\x12\x34\x5a\x00\x00" + p1 + bytes(corrupt) + p2 + b"\x5a\x01")
    pkts = []
    bad_total = 0
    while True:
        p, bad = take_packet_v2(buf)
        bad_total += bad
        if p is None:
            break
        pkts.append(p)

    assert len(pkts) == 2
    assert bad_total >= 2  # false 0x5A prefix + corrupted packet
    assert pkts[0][5] == 0x03 and pkts[0][6] == 10
    assert pkts[1][6] == 12
    assert bcd(pkts[0][2]) == 60
    assert decode_faults(pkts[0][5]) == "VIN_OVF|VOUT_UDF"
    assert decode_faults(0) == "OK"
    # Sequence drop across missing seq 11
    assert ((pkts[1][6] - pkts[0][6] - 1) & 0xFF) == 1
    # Partial trailing packet stays buffered
    assert bytes(buf) == b"\x5a\x01"


def test_v1_legacy_parser() -> None:
    p1 = _build_v1(3, 1, 0, 0x60, 50, 110)
    buf = bytearray(b"\x00\x01" + p1)
    p, bad = take_packet_v1(buf)
    assert p == p1
    assert bad == 0


def test_read_new_incremental_v3_v2_and_v1(tmp_path: Path) -> None:
    csv_v2 = tmp_path / "v2.csv"
    csv_v2.write_bytes(
        b"t,seq,mode,freeze,split,fps,peak,thr,fault,bad_crc,seq_drops\n"
        b"0.017,0,7,0,1,60,120,80,3,0,0\n"
        b"0.033,2,7,0,1,60,121"  # partial trailing line
    )
    with csv_v2.open("rb") as fh:
        rows, pos = read_new(fh, 0)
        assert len(rows) == 1
        assert rows[0] == (0.017, 0, 7, 0, 0, 1, 60, 120, 80, 3, 0, 0)

    # Complete the partial line
    with csv_v2.open("ab") as fh:
        fh.write(b",81,0,1,1\n")

    with csv_v2.open("rb") as fh:
        rows2, pos2 = read_new(fh, pos)
        assert len(rows2) == 1
        assert rows2[0] == (0.033, 2, 7, 0, 0, 1, 60, 121, 81, 0, 1, 1)
        assert pos2 > pos

    csv_v3 = tmp_path / "v3.csv"
    csv_v3.write_bytes(
        b"t,seq,mode,pre,freeze,split,fps,peak,thr,fault,bad_crc,seq_drops\n"
        b"0.017,5,8,3,0,1,60,18,64,0,0,0\n"
    )
    with csv_v3.open("rb") as fh:
        rows3, _ = read_new(fh, 0)
        assert rows3 == [(0.017, 5, 8, 3, 0, 1, 60, 18, 64, 0, 0, 0)]


def test_calc_seq_drops_handles_wraps_and_long_gaps() -> None:
    assert calc_seq_drops(10, 11, dt=0.017, fps=60) == 0
    assert calc_seq_drops(255, 0, dt=0.017, fps=60) == 0
    assert calc_seq_drops(250, 2, dt=0.133, fps=60) == 7
    assert calc_seq_drops(10, 11, dt=2.50, fps=60) == 0
    assert calc_seq_drops(10, 11, dt=4.30, fps=60) == 256
    assert calc_seq_drops(100, 88, dt=12.52, fps=60) == 755
