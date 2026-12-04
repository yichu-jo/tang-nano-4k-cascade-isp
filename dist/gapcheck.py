import io, os, glob

HOST = r"D:/qoderproject/qiansai/prj/m3_live/host"
out = []
files = sorted(glob.glob(os.path.join(HOST, "uart_log_*.csv")))
for f in files:
    with io.open(f, encoding="utf-8", errors="replace") as fh:
        head = fh.readline().strip().split(",")
        recs = []
        for line in fh:
            p = line.strip().split(",")
            if len(p) < 5:
                continue
            try:
                t = float(p[0])
            except Exception:
                continue
            recs.append((t, p[1], p[2], p[3], p[4]))
    if len(recs) < 3:
        continue
    # gaps > 1.0 s
    gaps = []
    for i in range(len(recs) - 1):
        d = recs[i + 1][0] - recs[i][0]
        if d >= 1.0:
            gaps.append((round(d, 2), recs[i][1], recs[i + 1][1], i))
    big = [g for g in gaps if g[0] >= 1.0]
    if big:
        out.append("%s  rows=%d" % (os.path.basename(f), len(recs)))
        for g in sorted(big, reverse=True):
            out.append("   gap %.2f s  mode %s -> %s  at idx %d" % (g[0], g[1], g[2], g[3]))
    # fps==0 runs
    z = [i for i, r in enumerate(recs) if r[4] == "0"]
    if z:
        runs = []
        s = z[0]
        prev = z[0]
        for k in z[1:]:
            if k != prev + 1:
                runs.append((s, prev))
                s = k
            prev = k
        runs.append((s, prev))
        out.append("   %s : fps=0 rows=%d runs=%s" % (
            os.path.basename(f), len(z),
            ["idx %d..%d (n=%d)" % (a, b, b - a + 1) for a, b in runs]))

io.open(r"D:/qoderproject/qiansai/dist/gapcheck.txt", "w", encoding="utf-8").write("\n".join(out))
print("written", len(out))
