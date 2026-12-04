import os
import csv
import time
from collections import Counter

HOST = "D:/qoderproject/qiansai/prj/m3_live/host"
OUT = "D:/qoderproject/qiansai/dist/logscan.txt"

L = []
files = sorted(f for f in os.listdir(HOST) if f.startswith("uart_log_") and f.endswith(".csv"))
L.append("日志份数=%d" % len(files))
allfps = Counter()
rows_total = 0
for fn in files:
    p = os.path.join(HOST, fn)
    st = os.stat(p)
    ts = []
    fps = Counter()
    modes = Counter()
    bad = 0
    with open(p, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        for r in rd:
            try:
                t = float(r["t"])
                f = int(r["fps"])
                m = int(r["mode"])
            except (TypeError, ValueError, KeyError):
                bad += 1
                continue
            ts.append(t)
            fps[f] += 1
            modes[m] += 1
            allfps[f] += 1
    n = sum(fps.values())
    rows_total += n
    span = (ts[-1] - ts[0]) if len(ts) >= 2 else 0
    rate = n / span if span else 0
    L.append("%s  改=%s  行=%d 跨度=%.1fs 包/s=%.2f fps值=%s mode数=%d 解析失败=%d" % (
        fn, time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)), n, span, rate,
        ",".join("%d:%d" % (k, v) for k, v in sorted(fps.items())), len(modes), bad))

L.append("")
L.append("有效行合计=%d" % rows_total)
L.append("全部日志 fps 列取值分布：%s" % ",".join("%d:%d" % (k, v) for k, v in sorted(allfps.items())))
tot = sum(allfps.values())
in5961 = sum(v for k, v in allfps.items() if 59 <= k <= 61)
L.append("落在 59~61 的行占比 = %.2f%% ；低于59 = %d 行；高于61 = %d 行" % (
    100.0 * in5961 / tot, sum(v for k, v in allfps.items() if k < 59), sum(v for k, v in allfps.items() if k > 61)))
long600 = []
L.append("")
L.append("跨度>=300s 的日志：")
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(L) + "\n")
print("done")
