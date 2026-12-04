import io, os, glob, statistics, collections

HOST = r"D:/qoderproject/qiansai/prj/m3_live/host"
out = []
files = sorted(glob.glob(os.path.join(HOST, "uart_log_*.csv")))
out.append("file                    thr  rows   uniq_t  max_same_t  med_gap  p90_gap  sum_gap_ge_1.5")
for f in files:
    rows = []
    bad = 0
    with io.open(f, encoding="utf-8", errors="replace") as fh:
        head = fh.readline().strip()
        has_thr = head.endswith("thr")
        for line in fh:
            p = line.strip().split(",")
            if len(p) < 2:
                bad += 1
                continue
            try:
                rows.append(float(p[0]))
            except Exception:
                bad += 1
    rows = [t for t in rows if t == t]
    rows.sort()
    gaps = [round(rows[i + 1] - rows[i], 4) for i in range(len(rows) - 1)]
    med = statistics.median(gaps) if gaps else 0
    p90 = sorted(gaps)[int(len(gaps) * 0.9)] if gaps else 0
    cnt = collections.Counter(rows)
    mx = max(cnt.values()) if cnt else 0
    big = sum(1 for g in gaps if g >= 1.5)
    out.append("%-22s %s %6d %7d %11d %9.3f %8.3f %8d  bad=%d" % (
        os.path.basename(f).replace("uart_log_", "").replace(".csv", ""),
        "Y" if has_thr else "-", len(rows), len(cnt), mx, med, p90, big, bad))

io.open(r"D:/qoderproject/qiansai/dist/csvsig.txt", "w", encoding="utf-8").write("\n".join(out))
print("ok")
