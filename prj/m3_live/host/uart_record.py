# A3 recorder: the only process allowed to touch the serial port.
#
#   run by hand:  python uart_record.py COM7 out.csv        (uart_curve.py starts it for you)
#
# It deliberately imports nothing but pyserial and prints nothing after the startup line, so that
# nothing in this process can be slowed by the plotting.  That was necessary but not sufficient: the
# bursts that made the curves lie came from read(512) itself - see the comment at the read call.  A
# recorder run on its own for 45 s produced 2423 packets in 33 distinct stamps, 102 per stamp, and
# 102 x 5 bytes is exactly the buffer it was asking for.
#
# What a gap means - measured, not assumed: a large gap is not the board stopping.  Board-side outages
# have their own signature, and uart_log_20261027_200126.csv row 8771 is a complete specimen: a 1.01 s gap
# (after a reset the sensor is re-initialised, so there really are no frames), then 21 rows of fps=0, with
# mode falling 2 -> 0 because a reset clears the operator counter.  The fps byte counts VSYNC edges over a
# whole second free-running off the 27 MHz oscillator (top_m3.v: sec_cnt/fps_disp), so it reads 0 whenever
# that window held no frames - it does not depend on this process receiving anything.
# The four large gaps show none of that: mode is identical on both sides, the first packet back reports 60,
# and nominal 16.7 ms spacing resumes with no catch-up burst.  So the board kept framing and kept sending;
# this process just never got those bytes.
#
# Packet, 115200-8N1, six bytes, started on every frame's VSYNC:
#   0  0xA5                                     sync
#   1  mode[7:4] | 00 | split[1] | freeze[0]
#   2  measured fps, packed BCD (0x37 -> 37)
#   3  luma histogram peak bin, 0..255
#   4  B1's mean-luma threshold, 0..255 (what the binary mode splits at)
#   5  XOR of bytes 0..4
#
# A row whose mode is -1 is a checksum-valid but nonsense packet (rejected); the plotter skips those.
import sys
import time

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
CSV = sys.argv[2] if len(sys.argv) > 2 else "uart_record.csv"
BAUD = 115200
PLEN = 6


def bcd(v):
    return (v >> 4) * 10 + (v & 0x0F)


def take_packet(buf):
    # A byte lost anywhere inside a packet makes its checksum fail, and the header is then the next
    # 0xA5, so the stream re-locks on its own without a separate framing state.
    while True:
        i = buf.find(b"\xa5")
        if i < 0:
            buf.clear()
            return None
        del buf[:i]
        if len(buf) < PLEN:
            return None
        p = bytes(buf[:PLEN])
        x = 0
        for b in p[:-1]:
            x ^= b
        if x == p[PLEN - 1]:
            del buf[:PLEN]
            return p
        del buf[:1]


def main():
    ser = serial.Serial(PORT, BAUD, timeout=0.05)
    # newline="\n" matters: the plotter tracks its read position in bytes, and Windows text mode would
    # turn every "\n" into "\r\n" and desync it.
    out = open(CSV, "w", newline="\n")
    out.write("t,mode,freeze,split,fps,peak,thr\n")
    out.flush()
    print("recorder: %s @ %d -> %s" % (PORT, BAUD, CSV))

    t0 = time.time()
    buf = bytearray()
    while True:
        # Read only what the driver already has, never a fixed 512.  pyserial on Windows treats
        # timeout as an *inactivity* timeout, not a total one: as long as bytes keep arriving,
        # read(512) keeps waiting for all 512.  At one 5-byte packet per frame that is 102 packets,
        # which is why every version of this tool stamped its packets in bursts 1.69 s apart - the
        # number matched the buffer size exactly, and no amount of thread or process splitting could
        # move it, because the wait was inside read(), not inside the scheduler.
        n = ser.in_waiting
        chunk = ser.read(n if n else 1)
        if not chunk:
            continue
        buf.extend(chunk)
        if len(buf) > 65536:
            buf.clear()
        n = 0
        while True:
            p = take_packet(buf)
            if p is None:
                break
            m, fl, f, pk, th = p[1] >> 4, p[1] & 3, bcd(p[2]), p[3], p[4]
            t = time.time() - t0
            n += 1
            if f > 99 or m > 15:
                out.write("%.3f,-1,0,0,0,0,0\n" % t)
                continue
            out.write("%.3f,%d,%d,%d,%d,%d,%d\n" % (t, m, fl & 1, (fl >> 1) & 1, f, pk, th))
        if n:
            out.flush()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
