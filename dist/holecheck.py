import io, os, glob, csv

HOST = r"D:/qoderproject/qiansai/prj/m3_live/host"
out = []
out.append("hole>=3.0s : last row before / first row after / any fps=0 within next 5 rows")
for f in sorted(glob.glob(os.path.join(HOST, "uart_log_*.csv"))):
    name = os.path.basename(f)
    rows = []
    with io.open(f, encoding="utf-8", errors="replace") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        for r in rd:
            if len(r) >= 5:
                rows.append(r)
    hits = []
    for i in range(len(rows) - 1):
        try:
            d = float(rows[i + 1][0]) - float(rows[i][0])
        except Exception:
            continue
        if d >= 3.0:
            after = rows[i + 1: i + 6]
            nz = [a[4] for a in after if a[4] == "0"]
            hits.append("idx %5d  dt=%7.2f  before(m=%s fps=%s) after(m=%s fps=%s)  zero_in_next5=%d  eof=%s"
                        % (i, d, rows[i][1], rows[i][4], rows[i + 1][1], rows[i + 1][4],
                           len(nz), "YES" if i + 6 >= len(rows) else ""))
    if hits:
        out.append("")
        out.append("### %s  rows=%d" % (name, len(rows)))
        out.extend(hits)

io.open(r"D:/qoderproject/qiansai/dist/holecheck.txt", "w", encoding="utf-8").write("\n".join(out))
print("written", len(out))
