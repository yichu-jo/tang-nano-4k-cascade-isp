# Telemetry recorder: the only process allowed to touch the serial port.
#
#   run by hand:  python uart_record.py COM7 out.csv [--v1]   (uart_curve.py starts it for you)
#
# Protocol v3/v2 (default, 115200-8N1, 8 bytes per frame VSYNC):
#   0  0x5A                                     sync
#   1  mode[7:4] | pre[3:2] | split[1] | freeze[0]
#   2  measured fps, packed BCD (0x60 -> 60)
#   3  luma histogram peak bin, 0..255
#   4  frame mean-luma threshold, 0..255
#   5  fault bitmask: [4]=~init_calib, [3]=cfg_err, [2]=pll_unlock, [1]=vout_udf, [0]=vin_ovf
#   6  frame sequence counter (mod 256)
#   7  CRC-8/SMBus (poly 0x07, init 0x00) over bytes 0..6
#
# Legacy v1 (--v1, 6 bytes):
#   0xA5, flag, fps_bcd, peak, thr, XOR(0..4)

import argparse
import sys
import time

BAUD = 115200
PLEN_V1 = 6
PLEN_V2 = 8

FAULT_NAMES = (
    (0x01, "VIN_OVF"),
    (0x02, "VOUT_UDF"),
    (0x04, "PLL_UNLK"),
    (0x08, "SCCB_ERR"),
    (0x10, "NO_CALIB"),
)


def bcd(v: int) -> int:
    return (v >> 4) * 10 + (v & 0x0F)


def crc8_smbus(data: bytes) -> int:
    c = 0
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if (c & 0x80) else ((c << 1) & 0xFF)
    return c


def decode_faults(mask: int) -> str:
    active = [name for bit, name in FAULT_NAMES if mask & bit]
    return "|".join(active) if active else "OK"


def calc_seq_drops(prev_seq: int, seq: int, dt: float | None = None, fps: float = 60.0) -> int:
    """Estimate dropped frames between two 8-bit sequence numbers, recovering >256-frame gaps via wall dt."""
    mod_drops = (seq - prev_seq - 1) & 0xFF
    if dt is None or dt <= 0:
        return mod_drops
    eff_fps = float(fps) if 1 <= fps <= 99 else 60.0
    est_excess = dt * eff_fps - (mod_drops + 1)
    if est_excess < 192.0:
        return mod_drops
    wraps = int((est_excess + 128.0) // 256.0)
    return mod_drops + wraps * 256


def take_packet_v1(buf: bytearray) -> tuple[bytes | None, int]:
    bad = 0
    while True:
        i = buf.find(b"\xa5")
        if i < 0:
            buf.clear()
            return None, bad
        del buf[:i]
        if len(buf) < PLEN_V1:
            return None, bad
        p = bytes(buf[:PLEN_V1])
        x = 0
        for b in p[:-1]:
            x ^= b
        if x == p[PLEN_V1 - 1]:
            del buf[:PLEN_V1]
            return p, bad
        bad += 1
        del buf[:1]


def take_packet_v2(buf: bytearray) -> tuple[bytes | None, int]:
    bad = 0
    while True:
        i = buf.find(b"\x5a")
        if i < 0:
            buf.clear()
            return None, bad
        del buf[:i]
        if len(buf) < PLEN_V2:
            return None, bad
        p = bytes(buf[:PLEN_V2])
        if crc8_smbus(p[:-1]) == p[PLEN_V2 - 1]:
            del buf[:PLEN_V2]
            return p, bad
        bad += 1
        del buf[:1]


def take_packet(buf: bytearray) -> bytes | None:
    """Backward-compatible wrapper returning v1 packet or None."""
    p, _ = take_packet_v1(buf)
    return p


def main() -> None:
    parser = argparse.ArgumentParser(description="FPGA UART telemetry recorder")
    parser.add_argument("port", nargs="?", default="COM3")
    parser.add_argument("csv", nargs="?", default="uart_record.csv")
    parser.add_argument("--v1", action="store_true", help="Decode legacy 6-byte 0xA5/XOR stream")
    args = parser.parse_args()

    import serial

    ser = serial.Serial(args.port, BAUD, timeout=0.05)
    # newline="\n" matters: uart_curve.py tracks its read position in bytes.
    out = open(args.csv, "w", newline="\n", encoding="ascii")
    if args.v1:
        out.write("t,mode,freeze,split,fps,peak,thr\n")
    else:
        out.write("t,seq,mode,pre,freeze,split,fps,peak,thr,fault,bad_crc,seq_drops\n")
    out.flush()
    print("recorder: %s @ %d (%s) -> %s" % (args.port, BAUD, "v1" if args.v1 else "v2", args.csv))

    t0 = time.time()
    buf = bytearray()
    bad_crc = 0
    seq_drops = 0
    prev_seq: int | None = None
    prev_t: float | None = None
    prev_fps = 0
    ok_pkts = 0

    try:
        while True:
            # Read only what the driver already has (avoid Windows read(512) 1.69s stall).
            n = ser.in_waiting
            chunk = ser.read(n if n else 1)
            if not chunk:
                continue
            buf.extend(chunk)
            if len(buf) > 65536:
                buf.clear()
            wrote = 0
            while True:
                if args.v1:
                    p, bad_inc = take_packet_v1(buf)
                else:
                    p, bad_inc = take_packet_v2(buf)
                bad_crc += bad_inc
                if p is None:
                    break
                t = time.time() - t0
                m, pr, fl, f, pk, th = p[1] >> 4, (p[1] >> 2) & 3, p[1] & 3, bcd(p[2]), p[3], p[4]
                if args.v1:
                    if f > 99 or m > 15:
                        out.write("%.3f,-1,0,0,0,0,0\n" % t)
                    else:
                        out.write("%.3f,%d,%d,%d,%d,%d,%d\n" % (t, m, fl & 1, (fl >> 1) & 1, f, pk, th))
                else:
                    fault, seq = p[5], p[6]
                    if f > 99 or m > 15:
                        out.write("%.3f,%d,-1,%d,0,0,0,0,0,%d,%d,%d\n" % (t, seq, pr, fault, bad_crc, seq_drops))
                    else:
                        if prev_seq is not None:
                            dt = (t - prev_t) if prev_t is not None else None
                            eff_fps = f if 1 <= f <= 99 else (prev_fps if 1 <= prev_fps <= 99 else 60)
                            seq_drops += calc_seq_drops(prev_seq, seq, dt=dt, fps=eff_fps)
                        prev_seq = seq
                        prev_t = t
                        if 1 <= f <= 99:
                            prev_fps = f
                        out.write(
                            "%.3f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n"
                            % (t, seq, m, pr, fl & 1, (fl >> 1) & 1, f, pk, th, fault, bad_crc, seq_drops)
                        )
                        ok_pkts += 1
                wrote += 1
            if wrote:
                out.flush()
    finally:
        out.close()
        ser.close()
        print("recorder summary: ok=%d bad_crc=%d seq_drops=%d" % (ok_pkts, bad_crc, seq_drops))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
