import io, os, csv

HOST = r"D:/qoderproject/qiansai/prj/m3_live/host"
PACK = ["uart_log_20261026_211509.csv", "uart_log_20261026_212326.csv",
        "uart_log_20261026_212809.csv", "uart_log_20261026_214550.csv",
        "uart_log_20261026_220341.csv", "uart_log_20261026_220553.csv",
        "uart_log_20261026_222825.csv", "uart_log_20261026_224249.csv",
        "uart_log_20261027_200126.csv", "uart_log_20261027_201259.csv",
        "uart_log_20261027_202345.csv", "uart_log_20261027_202455.csv"]

out = []
tot = 0
good = 0
excepts = []
zero_rows = {}
for name in PACK:
    p = os.path.join(HOST, name)
    with io.open(p, encoding="utf-8", errors="replace") as fh:
        rd = csv.reader(fh)
        next(rd)
        rows = [r for r in rd if len(r) >= 5]
    z = sum(1 for r in rows if r[4] == "0")
    if z:
        zero_rows[name] = z
    for i in range(len(rows) - 1):
        try:
            d = float(rows[i + 1][0]) - float(rows[i][0])
        except Exception:
            continue
        if d >= 1.0:
            tot += 1
            after = rows[i + 1]
            before = rows[i]
            ok = (after[4] in ("60", "61")) and not any(x[4] == "0" for x in rows[i + 1:i + 6])
            if ok:
                good += 1
            else:
                excepts.append("%s idx %d dt %.2f  before(m=%s fps=%s) after(m=%s fps=%s)"
                               % (name, i, d, before[1], before[4], after[1], after[4]))
            # mode zeroing check
            if before[1] != "0" and after[1] == "0":
                excepts.append("MODE-TO-ZERO %s idx %d dt %.2f m %s->%s fps_after=%s"
                               % (name, i, d, before[1], after[1], after[4]))

out.append("packaged uart_log files: %d ; holes >= 1.0 s: %d ; clean(after 60/61, no zero in next5): %d" % (len(PACK), tot, good))
out.append("files containing fps=0 rows: %s" % (zero_rows if zero_rows else "none"))
out.append("exceptions (%d):" % len(excepts))
out.extend(excepts)
io.open(r"D:/qoderproject/qiansai/dist/packholes.txt", "w", encoding="utf-8").write("\n".join(out))
print("written", len(out))
