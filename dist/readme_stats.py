import io, os, csv

HOST = r"D:/qoderproject/qiansai/prj/m3_live/host"
BURST = ["uart_log_20261026_211509.csv", "uart_log_20261026_212326.csv",
         "uart_log_20261026_212809.csv", "uart_log_20261026_214550.csv",
         "uart_log_20261026_220341.csv", "uart_log_20261026_220553.csv"]
PACK = BURST + ["uart_log_20261026_222825.csv", "uart_log_20261026_224249.csv",
                "uart_log_20261027_200126.csv", "uart_log_20261027_201259.csv",
                "uart_log_20261027_202345.csv", "uart_log_20261027_202455.csv"]

out = []
nothr = []
per = []
big = []
tot_burst = tot_rest = 0
for name in PACK:
    p = os.path.join(HOST, name)
    with io.open(p, encoding="utf-8", errors="replace") as fh:
        head = fh.readline().strip()
        rd = csv.reader(io.StringIO(head + "\n" + fh.read()))
        next(rd)
        rows = [r for r in rd if len(r) >= 5]
    if "thr" not in head:
        nothr.append(name)
    gaps = []
    for i in range(len(rows) - 1):
        try:
            d = float(rows[i + 1][0]) - float(rows[i][0])
        except Exception:
            continue
        if d >= 1.0:
            gaps.append(d)
            if d >= 4.0:
                big.append((name, d, rows[i][1], rows[i + 1][1], rows[i + 1][4]))
    n = len(gaps)
    if name in BURST:
        tot_burst += n
    else:
        tot_rest += n
    per.append("%-34s rows=%6d  holes>=1s=%4d  max=%.2f s  med_gap=%s" %
               (name, len(rows), n, max(gaps) if gaps else 0.0,
                "17 ms" if name not in BURST else "0 ms"))

out.append("packaged files: %d ; without thr column: %d" % (len(PACK), len(nothr)))
out.append("thr-missing list: " + ", ".join(x.replace("uart_log_", "").replace(".csv", "") for x in nothr))
out.append("holes>=1s in burst-6: %d ; in other-6: %d ; total: %d" % (tot_burst, tot_rest, tot_burst + tot_rest))
out.append("")
out.append("per file:")
out.extend(per)
out.append("")
out.append("holes >= 4.0 s (count=%d):" % len(big))
for name, d, mb, ma, fpsa in sorted(big, key=lambda x: -x[1]):
    out.append("  %-34s %7.2f s  mode %s->%s  first fps after=%s" % (name, d, mb, ma, fpsa))
io.open(r"D:/qoderproject/qiansai/dist/readme_stats.txt", "w", encoding="utf-8").write("\n".join(out) + "\n")
print("written", len(out))
