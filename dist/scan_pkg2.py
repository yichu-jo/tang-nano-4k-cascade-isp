# -*- coding: utf-8 -*-
"""两件事：① 绝对路径出现在哪些文件里；② 包内每份串口 CSV 的实测口径。

包内 CSV 是裁判唯一能自己算的原始数据，必须逐份确认它和文档说的话不矛盾。
用法：D:/python/python.exe dist/scan_pkg2.py
"""
import os
import re
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(ROOT, "_x")

out = []

# ① 绝对路径分布
pat = re.compile(r"[A-Za-z]:\\{1,2}[A-Za-z0-9_$.\\\ /:-]{3,}")
cnt = Counter()
samples = {}
for dirpath, dirnames, filenames in os.walk(PKG):
    for f in filenames:
        p = os.path.join(dirpath, f)
        rel = os.path.relpath(p, PKG).replace("\\", "/")
        try:
            s = open(p, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        ms = pat.findall(s)
        if ms:
            cnt[rel] = len(ms)
            samples[rel] = ms[0].strip()[:90]
out.append("== 绝对盘符路径分布（前 25 个文件）==")
for rel, n in cnt.most_common(25):
    out.append("  %5d  %-52s  例: %s" % (n, rel, samples[rel]))
out.append("  合计文件 %d 个" % len(cnt))
uniq = set(v for v in samples.values())
out.append("  出现过的根路径样本: %s" % sorted(set(re.match(r"[A-Za-z]:\\[^\\\"]*", v).group(0) for v in samples.values() if re.match(r"[A-Za-z]:\\[^\\\"]*", v))))

# ② 串口 CSV 口径
out.append("")
out.append("== 包内串口 CSV 逐份实测 ==")
out.append("  文件名 / 行数 / 时长 / 档位变化次数 / fps 分布 / 最大帧间隔 / 冻结·分屏是否出现")
csvs = []
for dirpath, dirnames, filenames in os.walk(PKG):
    for f in sorted(filenames):
        if f.endswith(".csv"):
            csvs.append(os.path.relpath(os.path.join(dirpath, f), PKG).replace("\\", "/"))
for rel in csvs:
    p = os.path.join(PKG, rel.replace("/", os.sep))
    rows = []
    with open(p, encoding="utf-8", errors="replace") as fh:
        head = fh.readline().strip()
        for line in fh:
            a = line.strip().split(",")
            if len(a) >= 5:
                try:
                    rows.append(a)
                except Exception:
                    pass
    if not rows:
        out.append("  %-52s 空/无法解析  表头=%s" % (rel, head))
        continue
    hdr = [h.strip().lower() for h in head.split(",")]
    def col(name):
        return hdr.index(name) if name in hdr else None
    it, im, ifz, isp, ifps = col("t"), col("mode"), col("freeze"), col("split"), col("fps")
    if None in (it, im, ifps):
        out.append("  %-52s 表头不是 t,mode,...：%s" % (rel, head))
        continue
    try:
        ts = [float(r[it]) for r in rows]
        modes = [r[im] for r in rows]
        fpss = [int(r[ifps]) for r in rows if r[ifps].strip().isdigit()]
    except (ValueError, IndexError):
        out.append("  %-52s 解析失败" % rel)
        continue
    sw = sum(1 for a, b in zip(modes, modes[1:]) if a != b)
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    fz = sum(1 for r in rows if ifz is not None and r[ifz].strip() == "1")
    sp = sum(1 for r in rows if isp is not None and r[isp].strip() == "1")
    from collections import Counter as C
    fd = C(fpss)
    top = " ".join("%d×%d" % (k, v) for k, v in sorted(fd.items())[-4:])
    out.append("  %-46s n=%6d %6.1fs 换档%2d fps中位%3d 高段[%s] 最大间隔%5.2fs 冻结%5d 分屏%5d"
               % (rel, len(rows), ts[-1] - ts[0], sw, sorted(fpss)[len(fpss)//2] if fpss else -1,
                  top, max(gaps) if gaps else 0, fz, sp))

with open(os.path.join(ROOT, "pkg_scan2.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
print("ok csv=%d pathfiles=%d" % (len(csvs), len(cnt)))
