# Telemetry v3 host: draw the FPGA's per-frame report as live curves + fault diagnostics.
#
#   wiring:   FPGA pin 48 (O_uart_tx, 3.3V) -> module RXD,  board GND -> module GND
#   install:  pip install pyserial matplotlib
#   run:      python uart_curve.py COM7 [--v1]
#
# Separate recorder subprocess isolates pyserial from matplotlib's GIL stall.
import os
import subprocess
import sys
import time
from collections import deque

FAULT_NAMES = (
    (0x01, "VIN_OVF"),
    (0x02, "VOUT_UDF"),
    (0x04, "PLL_UNLK"),
    (0x08, "SCCB_ERR"),
    (0x10, "NO_CALIB"),
)


def decode_faults(mask: int) -> str:
    active = [name for bit, name in FAULT_NAMES if mask & bit]
    return "|".join(active) if active else "OK"


HERE = os.path.dirname(os.path.abspath(__file__))
RECORDER = os.path.join(HERE, "uart_record.py")
DRAW_STEP = 0.05  # s of arrival time per plotted point: 20 pts/s, 60 s of history
SPAN = 60.0
DROP_S = 0.1


def read_new(fh, pos: int) -> tuple[list[tuple], int]:
    """Read complete lines appended since byte offset `pos`.

    Returns unified 12-tuples:
      (t, seq, mode, pre, freeze, split, fps, peak, thr, fault, bad_crc, seq_drops)
    Supports v3 (12-column), v2 (11-column), and legacy v1 (7-column) CSVs.
    """
    fh.seek(pos)
    blob = fh.read()
    if not blob:
        return [], pos
    end = blob.rfind(b"\n")
    if end < 0:
        return [], pos
    pos += end + 1
    rows = []
    for line in blob[:end].decode("ascii", "replace").split("\n"):
        c = line.strip().split(",")
        try:
            if len(c) == 12:
                rows.append(tuple([float(c[0])] + [int(x) for x in c[1:]]))
            elif len(c) == 11:
                t = float(c[0])
                seq, m, fz, sp, fps, pk, th, flt, bc, sd = [int(x) for x in c[1:]]
                rows.append((t, seq, m, 0, fz, sp, fps, pk, th, flt, bc, sd))
            elif len(c) == 7:
                t = float(c[0])
                m, fz, sp, fps, pk, th = [int(x) for x in c[1:]]
                rows.append((t, 0, m, 0, fz, sp, fps, pk, th, 0, 0, 0))
        except ValueError:
            continue
    return rows, pos


def emit(ts, fps, peak, thr, mode, acc, pre=None):
    ts.append(acc[-1][0])
    fps.append(sum(r[6] for r in acc) / len(acc))
    peak.append(acc[-1][7])
    thr.append(acc[-1][8])
    mode.append(acc[-1][2])
    if pre is not None:
        pre.append(acc[-1][3])


def main() -> None:
    port = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "COM3"
    v1_flag = ["--v1"] if "--v1" in sys.argv else []
    csv_path = os.path.join(HERE, "uart_log_%s.csv" % time.strftime("%Y%m%d_%H%M%S"))

    proc = subprocess.Popen([sys.executable, RECORDER, port, csv_path, *v1_flag], cwd=HERE)
    t0 = time.time()
    while not os.path.exists(csv_path) and proc.poll() is None:
        time.sleep(0.05)
    if proc.poll() is not None:
        print("recorder exited (rc=%d): wrong COM port, or held by another program" % proc.returncode)
        return
    fh = open(csv_path, "rb")
    print("plotting %s, ctrl-C stops both" % csv_path)

    maxlen = int(SPAN / DRAW_STEP) + 8
    ts = deque(maxlen=maxlen)
    fps = deque(maxlen=maxlen)
    peak = deque(maxlen=maxlen)
    thr = deque(maxlen=maxlen)
    mode = deque(maxlen=maxlen)
    pre = deque(maxlen=maxlen)
    pos = 0
    n_ok = n_bad_pkt = n_drop = 0
    worst_drop = 0.0
    row_t = None
    acc = []
    last_draw = last_print = 0.0
    prev_n, prev_t = 0, 0.0
    cur = None

    import matplotlib.pyplot as plt

    plt.ion()
    fig, ax = plt.subplots(5, 1, sharex=True, figsize=(9, 8))
    fig.canvas.manager.set_window_title("Tang Nano 4K live frame report (v3)")
    lines = []
    for a, label, ylim in (
        (ax[0], "fps", (0, 80)),
        (ax[1], "peak bin", (0, 256)),
        (ax[2], "thr", (0, 256)),
        (ax[3], "mode", (-0.5, 15.5)),
        (ax[4], "pre", (-0.4, 3.4)),
    ):
        (ln,) = a.plot([], [], lw=0.9)
        a.set_ylabel(label)
        a.set_ylim(*ylim)
        a.grid(alpha=0.3)
        lines.append(ln)
    ax[4].set_yticks([0, 1, 2, 3], ["P0", "P1", "P2", "P3"])
    ax[0].set_title("no packets yet")
    ax[4].set_xlabel("seconds")

    try:
        while True:
            rows, pos = read_new(fh, pos)
            for r in rows:
                if row_t is not None and r[0] - row_t > DROP_S:
                    n_drop += 1
                    worst_drop = max(worst_drop, r[0] - row_t)
                row_t = r[0]
                if r[2] < 0:
                    n_bad_pkt += 1
                    continue
                n_ok += 1
                cur = r
                if acc and r[0] - acc[0][0] >= DRAW_STEP:
                    emit(ts, fps, peak, thr, mode, acc, pre)
                    acc = []
                acc.append(r)
            if acc and time.time() - t0 - acc[-1][0] > DRAW_STEP:
                emit(ts, fps, peak, thr, mode, acc, pre)
                acc = []

            now = time.time() - t0
            if now - last_draw >= 0.2:
                last_draw = now
                x = list(ts)
                lines[0].set_data(x, list(fps))
                lines[1].set_data(x, list(peak))
                lines[2].set_data(x, list(thr))
                lines[3].set_data(x, list(mode))
                lines[4].set_data(x, list(pre))
                ax[0].set_xlim(max(0.0, now - SPAN), max(SPAN, now))
                fig.canvas.draw_idle()
                fig.canvas.flush_events()

            if now - last_print >= 1.0:
                last_print = now
                dt = now - prev_t
                rate = (n_ok - prev_n) / dt if dt > 0 else 0.0
                prev_n, prev_t = n_ok, now
                lag = now - cur[0] if cur else 0.0
                fh.seek(0, 2)
                unread = fh.tell() - pos
                if lag > 0.5:
                    state = (
                        ("%d B unread (draw lag)" % unread)
                        if unread
                        else ("SILENT %.1f s (recorder alive=%s)" % (lag, proc.poll() is None))
                    )
                else:
                    state = "live"
                bad_crc = cur[10] if cur else 0
                seq_drops = cur[11] if cur else 0
                fault_str = decode_faults(cur[9]) if cur else "-"
                ax[0].set_title(
                    "%d pkts %.1f/s crc_err=%d seq_drop=%d gaps=%d fault=%s %s"
                    % (n_ok, rate, bad_crc, seq_drops, n_drop, fault_str, state)
                )
                if cur:
                    print(
                        "t=%5.0f %2d/s seq=%3d mode=%02d pre=P%d fz=%d sp=%d fps=%2d pk=%3d thr=%3d "
                        "fault=%s crc_err=%d seq_drop=%d"
                        % (now, rate, cur[1], cur[2], cur[3], cur[4], cur[5], cur[6], cur[7], cur[8],
                           fault_str, bad_crc, seq_drops)
                    )
                else:
                    print(
                        "t=%5.0f  0/s recorder alive=%s <- check GND, pin 48, board power"
                        % (now, proc.poll() is None)
                    )
            time.sleep(0.005)
    finally:
        proc.terminate()
        fh.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
