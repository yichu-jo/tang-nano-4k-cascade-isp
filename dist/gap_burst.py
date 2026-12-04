# -*- coding: utf-8 -*-
"""确认"爆突族"日志的盖章周期是否等于旧 read(512) 的排空周期。

6 字节/包、115200-8N1、每帧 VSYNC 一包 => 102 包填满 512 缓冲需 102 x 16.67 ms = 1.69 s。
若这些文件的" burst 间期"中位数落在 1.7 s 附近，就证明时间戳是排空时刻而非到达时刻。
"""
import os
import statistics

Y = r"D:\qoderproject\qiansai\dist\_y\prj\m3_live\host"
OLD = ["uart_log_20261026_211509.csv", "uart_log_20261026_212326.csv",
       "uart_log_20261026_212809.csv", "uart_log_20261026_214550.csv",
       "uart_log_20261026_220341.csv", "uart_log_20261026_220553.csv"]
NEW = ["uart_log_20261026_222825.csv", "uart_log_20261026_224249.csv",
       "uart_log_20261027_200126.csv", "uart_log_20261027_202345.csv",
       "uart_log_20261027_202455.csv", "solo.csv"]


def ts(p):
    out = []
    with open(p, encoding="utf-8", errors="replace") as fh:
        fh.readline()
        for line in fh:
            a = line.split(",")
            try:
                out.append(float(a[0]))
            except (ValueError, IndexError):
                pass
    return out


L = ["旧版特征：burst 间期应约 1.69 s（=102 包 x 16.67 ms，正好是 512 字节缓冲）", ""]
for tag, names in (("修好前/爆突族", OLD), ("参照/等距族", NEW)):
    L.append("== %s ==" % tag)
    for f in names:
        t = ts(os.path.join(Y, f))
        if len(t) < 50:
            continue
        g = [t[i + 1] - t[i] for i in range(len(t) - 1)]
        # burst 间期 = 所有 >50 ms 的间隔
        big = [x for x in g if x > 0.05]
        med_big = statistics.median(big) if big else 0.0
        L.append("  %-34s n=%5d 总时长%7.1fs 间隔中位%5.1fms >50ms间隔中位%6.3fs 最大%7.2fs"
                 % (f, len(t), t[-1] - t[0], statistics.median(g) * 1000, med_big, max(g)))
    L.append("")
with open(r"D:\qoderproject\qiansai\dist\gap_burst.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(L) + "\n")
print("done")
