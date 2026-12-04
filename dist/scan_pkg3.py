# -*- coding: utf-8 -*-
"""③ 包内日志里 fps 低于 59 的段落到底有多少、发生在哪一档
   ④ 从 b68 的构建日志里抽资源占用与时序结论，和文档口径对表
"""
import os
import re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(ROOT, "_x")
out = []

out.append("== 包内日志：fps 全分布 + 低 fps 落在哪一档 ==")
for dirpath, dirnames, filenames in os.walk(PKG):
    for f in sorted(filenames):
        if not f.endswith(".csv"):
            continue
        rel = os.path.relpath(os.path.join(dirpath, f), PKG).replace("\\", "/")
        p = os.path.join(dirpath, f)
        with open(p, encoding="utf-8", errors="replace") as fh:
            head = fh.readline().strip().split(",")
            if "fps" not in head or "mode" not in head:
                continue
            hi, mi = head.index("fps"), head.index("mode")
            dist = Counter()
            lowmode = defaultdict(int)
            lows = []
            for ln, line in enumerate(fh, start=2):
                a = line.strip().split(",")
                if len(a) <= max(hi, mi) or not a[hi].strip().isdigit():
                    continue
                v = int(a[hi])
                dist[v] += 1
                if v < 59:
                    lowmode[a[mi]] += 1
                    if len(lows) < 6:
                        lows.append("行%d mode=%s fps=%d" % (ln, a[mi], v))
        n = sum(dist.values())
        low = sum(v for k, v in dist.items() if k < 59)
        out.append("  %-46s n=%6d 低59占 %5.2f%%  分布%s" % (
            rel, n, 100.0 * low / n if n else 0, sorted(dist.items())))
        if low:
            out.append("        低 fps 的档位: %s   样本: %s" % (dict(lowmode), "; ".join(lows)))

out.append("")
out.append("== b68 构建日志：资源与时序 ==")
for name in ("b68.log", "b68b.log", "build_b68_final.log", "b66_final.log"):
    p = os.path.join(PKG, "prj", "m3_live", name)
    if not os.path.exists(p):
        continue
    s = open(p, encoding="utf-8", errors="replace").read()
    keep = []
    for pat in (r"Logic\s*:\s*\d+/\d+[^|]*", r"Register\s*:\s*\d+/\d+",
                r"CLS\s*:\s*\d+/\d+", r"BSRAM[^|]{0,40}", r"Total number\s*:\s*\d+",
                r"slack[^\n]{0,60}", r"violated[^\n]{0,80}", r"Timing[^\n]{0,60}"):
        for m in re.findall(pat, s):
            keep.append(m.strip()[:110])
    ded = []
    for k in keep:
        if k not in ded:
            ded.append(k)
    out.append("  --- %s ---" % name)
    for k in ded[:26]:
        out.append("      " + k)

with open(os.path.join(ROOT, "pkg_scan3.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
print("ok")
