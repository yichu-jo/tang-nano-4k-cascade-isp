# -*- coding: utf-8 -*-
"""判定包内 CSV 里的大空档到底是"上位机卡住后一次性排空"还是"板子真的停发"。

判据：板子每帧 VSYNC 发一包，60 fps => 正常间隔约 16.7 ms。
  - 空档后立刻恢复 ~16.7 ms 等距 => 那段时间线上没有包 => 板子侧停发
  - 空档后出现一小撮时间戳几乎相同(t 间隔 << 16.7 ms)的行 => 主机当时没读，
    数据攒在驱动缓冲里，恢复后一次性排空并统一盖章 => 主机侧停顿
"""
import os
import statistics

Y = r"D:\qoderproject\qiansai\dist\_y"
HOST = os.path.join(Y, "prj", "m3_live", "host")
EV = os.path.join(Y, "prj", "m3_live", "evidence")
IDEAL = 1 / 60.0


def load(p):
    rows = []
    with open(p, encoding="utf-8", errors="replace") as fh:
        head = fh.readline().strip()
        for line in fh:
            a = line.strip().split(",")
            if len(a) < 5:
                continue
            try:
                rows.append((float(a[0]), int(a[1]), int(a[2]), int(a[3]), int(a[4])))
            except ValueError:
                continue
    return head, rows


L = ["判据：每帧 VSYNC 一包，60 fps => 间隔应约 %.1f ms" % (IDEAL * 1000), ""]
for d, tag in ((HOST, "host"), (EV, "evidence")):
    if not os.path.isdir(d):
        continue
    for f in sorted(os.listdir(d)):
        if not f.endswith(".csv"):
            continue
        head, rows = load(os.path.join(d, f))
        if len(rows) < 20:
            L.append("%-14s %-34s 行数 %d，跳过" % (tag, f, len(rows)))
            continue
        gaps = [(rows[i + 1][0] - rows[i][0], i) for i in range(len(rows) - 1)]
        med = statistics.median([g for g, _ in gaps])
        L.append("%-14s %-34s n=%5d 间隔中位 %.1f ms（理想 16.7）" % (tag, f, len(rows), med * 1000))
        big = sorted(gaps, reverse=True)[:4]
        for g, i in big:
            if g < 1.0:
                continue
            b = rows[i]
            # 空档之后连续 8 行的间隔，判断是"排空成一小撮"还是"直接恢复等距"
            aft = [rows[j + 1][0] - rows[j][0] for j in range(i + 1, min(i + 9, len(rows) - 1))]
            n_tight = sum(1 for a in aft if a < IDEAL / 3)
            L.append("      空档 %6.2fs 于行 %5d  前一行 t=%.3f mode=%d fps=%d | 后一行 mode=%d fps=%d"
                     % (g, i + 1, b[0], b[1], b[4], rows[i + 1][1], rows[i + 1][4]))
            L.append("      其后 8 个间隔: %s  => 密集行 %d/8 %s"
                     % (" ".join("%.1f" % (a * 1000) for a in aft), n_tight,
                        "主机排空(攒包)" if n_tight >= 3 else "板子停发"))
        L.append("")
with open(r"D:\qoderproject\qiansai\dist\gap_verdict.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(L) + "\n")
print("done", len(L))
