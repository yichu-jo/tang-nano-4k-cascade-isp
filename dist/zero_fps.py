# -*- coding: utf-8 -*-
"""板子停止出帧时是否仍在发包？查 200126 的 fps=0 行与空档的相对位置。

若 fps=0 的行密集出现在空档边界且行距仍是 16.7 ms，说明"没帧"时链路照发；
那么纯空档（线上无包）就不能解释成"传感器停帧"。
"""
import os

Y = r"D:\qoderproject\qiansai\dist\_y\prj\m3_live\host"
for f in ["uart_log_20261027_200126.csv", "uart_log_20261026_222825.csv",
          "uart_log_20261027_201259.csv"]:
    p = os.path.join(Y, f)
    rows = []
    with open(p, encoding="utf-8", errors="replace") as fh:
        fh.readline()
        for i, line in enumerate(fh):
            a = line.strip().split(",")
            if len(a) >= 5:
                rows.append((i + 2, float(a[0]), int(a[1]), int(a[2]), int(a[3]), int(a[4])))
    L = ["== %s  行数 %d ==" % (f, len(rows))]
    zero = [r for r in rows if r[5] == 0]
    L.append("fps=0 的行 %d 个" % len(zero))
    for r in zero[:8]:
        L.append("   行%-6d t=%9.3f mode=%d freeze=%d split=%d fps=%d" % r)
    # 空档边界附近 20 行
    gaps = [(rows[i + 1][1] - rows[i][1], i) for i in range(len(rows) - 1)]
    g, i = max(gaps)
    L.append("最大空档 %.2fs 起于行 %d，展开其附近：" % (g, rows[i][0]))
    for r in rows[max(0, i - 3):i + 6]:
        nxt = rows[rows.index(r) + 1] if rows.index(r) + 1 < len(rows) else r
        L.append("   行%-6d t=%9.3f mode=%d freeze=%d split=%d fps=%d  -> 下一行间隔 %6.1f ms"
                 % (r[0], r[1], r[2], r[3], r[4], r[5], (nxt[1] - r[1]) * 1000))
    with open(r"D:\qoderproject\qiansai\dist\zero_fps.txt", "a", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n\n")
print("done")
