import io, csv

HOST = r"D:/qoderproject/qiansai/prj/m3_live/host"
out = []

def dump(name, lo, hi, label):
    p = io.open(HOST + "/" + name, encoding="utf-8", errors="replace")
    rd = list(csv.reader(p))
    head = rd[0]
    rows = rd[1:]
    out.append("== %s  %s  (data idx, file line = idx+2)" % (name, label))
    out.append("   header: " + ",".join(head))
    prev = None
    for i in range(max(0, lo), min(len(rows), hi)):
        t = float(rows[i][0])
        d = "" if prev is None else "  dt=%.3f" % (t - prev)
        out.append("   idx %4d line %4d  t=%9.3f  mode=%s fr=%s sp=%s fps=%s peak=%s thr=%s%s"
                   % (i, i + 2, t, rows[i][1], rows[i][2], rows[i][3], rows[i][4],
                      rows[i][5] if len(rows[i]) > 5 else "-",
                      rows[i][6] if len(rows[i]) > 6 else "-", d))
        prev = t
    out.append("")

dump("uart_log_20261031_161618.csv", 4, 36, "29.45s gap then fps=0 run")
dump("uart_log_20261031_151637.csv", 26, 46, "2 fps=0 rows")
dump("uart_log_20261031_154043.csv", 836, 906, "59 fps=0 rows, check preceding gaps")
dump("uart_log_20261027_200126.csv", 8764, 8794, "doc canonical sample")

io.open(r"D:/qoderproject/qiansai/dist/gaprows.txt", "w", encoding="utf-8").write("\n".join(out))
print("written", len(out))
