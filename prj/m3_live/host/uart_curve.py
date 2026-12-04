# A3 host: draw the FPGA's per-frame report as live curves.
#
#   wiring:   FPGA pin 48 (O_uart_tx, 3.3V) -> module RXD,  board GND -> module GND
#   install:  pip install pyserial matplotlib
#   run:      python uart_curve.py COM7
#
# This process never touches the serial port.  It starts uart_record.py as a child process and reads
# what that writes to the CSV, because a matplotlib draw here holds the GIL for up to 1.7 s and a
# reader *thread* inside this same process froze along with it - 7442 packets landed on 126 distinct
# arrival stamps, worst burst 103 packets sharing one timestamp.  Threads share the interpreter lock;
# processes do not, so the stamps in the CSV are now the ones the packets really got.  Two things
# follow for anyone reading the curves:
#   * a gap in the CSV is real - the transmitter never queues, so it means frames went by unsent;
#   * the plot may lag the board, because it is the slow part, which is why the title prints the lag.
# The rate is a difference of row counts over wall time, so a slow draw cannot inflate it either: the
# packets are all still counted, only read late, and then placed at their true arrival times.
#
# Because of both of the above, "0 pkt/s" in the title can only mean the line went silent.  The plotter
# therefore also counts dropouts (arrival gaps over 0.1 s, plus the worst one) so a stalled rate explains
# itself instead of looking like a broken tool.  In the 22:28 capture all 23 of them had the board's own
# fps field still at 60 or 61 - the camera and the packet generator never stopped, so the bits were lost
# between pin 48 and the module's RXD - and not one produced a rejected byte.  A loose wire leaves RXD
# floating high, which is idle: nothing to frame, nothing to reject.
import os
import subprocess
import sys
import time
from collections import deque

import matplotlib.pyplot as plt

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
HERE = os.path.dirname(os.path.abspath(__file__))
RECORDER = os.path.join(HERE, "uart_record.py")
CSV = os.path.join(HERE, "uart_log_%s.csv" % time.strftime("%Y%m%d_%H%M%S"))
DRAW_STEP = 0.05  # s of arrival time per plotted point: 20 pts/s, 60 s of history on screen
SPAN = 60.0  # s of history the x axis shows
DROP_S = 0.1  # an arrival gap this long is at least six frame periods: the transmitter skipped them


def read_new(fh, pos):
    # The rows appended to the CSV since pos, as (rows, new_pos).  A trailing partial line is left for
    # the next pass, so a read can never split a record.  fh must be binary: the recorder is appending
    # while we read, so the only offset that survives is a plain byte count.  Reading text mode let
    # Windows turn each "\n" into "\r\n", which desynced the offset - it first re-counted old rows
    # (106 pkt/s for a true 60) and then landed mid-line, where float("") raised.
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
        c = line.split(",")
        if len(c) != 7:
            continue
        try:
            rows.append(tuple([float(c[0])] + [int(x) for x in c[1:]]))
        except ValueError:  # the header line
            continue
    return rows, pos


def emit(ts, fps, peak, thr, mode, acc):
    # One plotted point per DRAW_STEP of arrival time: fps averaged over the group, mode, peak and
    # threshold as last seen, positioned at the newest packet in the group.
    ts.append(acc[-1][0])
    fps.append(sum(r[4] for r in acc) / len(acc))
    peak.append(acc[-1][5])
    thr.append(acc[-1][6])
    mode.append(acc[-1][1])


def main():
    proc = subprocess.Popen([sys.executable, RECORDER, PORT, CSV], cwd=HERE)
    t0 = time.time()
    while not os.path.exists(CSV) and proc.poll() is None:
        time.sleep(0.05)
    if proc.poll() is not None:
        print("recorder exited (rc=%d): wrong COM port, or the port is held by another program"
              % proc.returncode)
        return
    fh = open(CSV, "rb")
    print("plotting %s, ctrl-C stops both" % CSV)

    maxlen = int(SPAN / DRAW_STEP) + 8
    ts = deque(maxlen=maxlen)
    fps = deque(maxlen=maxlen)
    peak = deque(maxlen=maxlen)
    thr = deque(maxlen=maxlen)
    mode = deque(maxlen=maxlen)
    pos = 0
    n_ok = n_bad = 0
    n_drop = 0  # arrival gaps over DROP_S: real silence on the line, counted so the title can say so
    worst_drop = 0.0
    row_t = None  # arrival time of the previous row, for the gap test
    acc = []  # rows feeding the point currently being built
    last_draw = last_print = 0.0
    prev_n, prev_t = 0, 0.0
    cur = None  # newest real sample (t, mode, freeze, split, fps, peak, thr), for the heartbeat line

    plt.ion()
    fig, ax = plt.subplots(4, 1, sharex=True, figsize=(9, 7))
    fig.canvas.manager.set_window_title("Tang Nano 4K live frame report")
    lines = []
    for a, label, ylim in ((ax[0], "fps", (0, 80)), (ax[1], "peak bin", (0, 256)),
                           (ax[2], "thr", (0, 256)), (ax[3], "mode", (-0.5, 15.5))):
        (ln,) = a.plot([], [], lw=0.9)
        a.set_ylabel(label)
        a.set_ylim(*ylim)  # fixed, so the draw never has to re-scale
        a.grid(alpha=0.3)
        lines.append(ln)
    ax[0].set_title("no packets yet")
    ax[3].set_xlabel("seconds")

    try:
        while True:
            rows, pos = read_new(fh, pos)
            for r in rows:
                if row_t is not None and r[0] - row_t > DROP_S:
                    n_drop += 1
                    worst_drop = max(worst_drop, r[0] - row_t)
                row_t = r[0]
                if r[1] < 0:
                    n_bad += 1
                    continue
                n_ok += 1
                cur = r
                if acc and r[0] - acc[0][0] >= DRAW_STEP:
                    emit(ts, fps, peak, thr, mode, acc)
                    acc = []
                acc.append(r)
            if acc and time.time() - t0 - acc[-1][0] > DRAW_STEP:
                emit(ts, fps, peak, thr, mode, acc)  # flush the tail so the curve reaches the present
                acc = []

            now = time.time() - t0
            if now - last_draw >= 0.2:  # matplotlib is the slow part; ask it for 5 Hz, not 20
                last_draw = now
                x = list(ts)
                lines[0].set_data(x, list(fps))
                lines[1].set_data(x, list(peak))
                lines[2].set_data(x, list(thr))
                lines[3].set_data(x, list(mode))
                ax[0].set_xlim(max(0.0, now - SPAN), max(SPAN, now))
                fig.canvas.draw_idle()
                fig.canvas.flush_events()

            if now - last_print >= 1.0:
                last_print = now
                dt = now - prev_t
                rate = (n_ok - prev_n) / dt if dt > 0 else 0.0
                prev_n, prev_t = n_ok, now
                lag = now - cur[0] if cur else 0.0
                # "0 pkt/s" has two very different causes, and only one of them is the wire: check whether
                # the CSV has bytes this process has not read yet.  Unread bytes = the plotter is the slow
                # part; nothing unread and still stale = the source really went silent.
                fh.seek(0, 2)
                unread = fh.tell() - pos
                if lag > 0.5:
                    state = ("%d B unread by this plot (draw is the slow part)" % unread) if unread \
                        else ("SILENT %.1f s (recorder alive=%s)" % (lag, proc.poll() is None))
                else:
                    state = "live"
                ax[0].set_title("%d pkts  %.1f pkt/s  %d rej  %d dropouts (worst %.1fs)  %s"
                                % (n_ok, rate, n_bad, n_drop, worst_drop, state))
                if cur:
                    print("t=%5.0f  %2d pkt/s  lag %4.1f s  dropouts %d  mode %02d  freeze %d  split %d"
                          "  fps %2d  peak %3d  thr %3d"
                          % (now, rate, lag, n_drop, cur[1], cur[2], cur[3], cur[4], cur[5], cur[6]))
                else:
                    print("t=%5.0f   0 pkt/s   recorder alive=%s"
                          "  <- nothing decodable: check GND, pin contact, board powered"
                          % (now, proc.poll() is None))
            time.sleep(0.005)
    finally:
        proc.terminate()
        fh.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
