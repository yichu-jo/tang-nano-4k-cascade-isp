import csv, glob, os

PROJ = r"D:/qoderproject/qiansai"
out = []
tot = {}
files = sorted(glob.glob(os.path.join(PROJ, "prj", "m3_live", "host", "uart_log_*.csv")))
out.append("CSV 文件数 = %d" % len(files))
for f in files:
    c = {(0, 0): 0, (0, 1): 0, (1, 0): 0, (1, 1): 0}
    modes_both = set()
    modes_frz = set()
    modes_spl = set()
    n = 0
    with open(f, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                m = int(row["mode"]); fz = int(row["freeze"]); sp = int(row["split"])
            except Exception:
                continue
            if m < 0 or fz not in (0, 1) or sp not in (0, 1):
                continue
            n += 1
            c[(fz, sp)] += 1
            if fz and sp:
                modes_both.add(m)
            if fz:
                modes_frz.add(m)
            if sp:
                modes_spl.add(m)
    for k, v in c.items():
        tot[k] = tot.get(k, 0) + v
    out.append("%-38s n=%-6d 双关=%-6d 仅冻结=%-6d 仅分屏=%-6d 同时=%-6d  冻结档=%s 分屏档=%s 同时档=%s"
               % (os.path.basename(f), n, c[(0, 0)], c[(1, 0)], c[(0, 1)], c[(1, 1)],
                  sorted(modes_frz), sorted(modes_spl), sorted(modes_both)))

out.append("")
out.append("=== 全量汇总 ===")
for k in [(0, 0), (1, 0), (0, 1), (1, 1)]:
    out.append("freeze=%d split=%d : %d 行" % (k[0], k[1], tot.get(k, 0)))
out.append("")
out.append("红色（两者都开）出现过吗：%s" % ("是" if tot.get((1, 1), 0) > 0 else "否，0 行"))
out.append("青色（仅冻结）出现过吗：%s" % ("是" if tot.get((1, 0), 0) > 0 else "否"))
out.append("洋红（仅分屏）出现过吗：%s" % ("是" if tot.get((0, 1), 0) > 0 else "否"))

with open(os.path.join(PROJ, "dist", "redflag_check.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
print("ok")
