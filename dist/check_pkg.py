# -*- coding: utf-8 -*-
"""代码包穷举自查：条目清单、排除断言、按 .gprj 编译清单反查缺件。

用法：D:/python/python.exe dist/check_pkg.py
（先把 rar 解到 dist/_x/ 再跑）
"""
import os
import re
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(ROOT, "_x")

lines = []
files = []
for dirpath, dirnames, filenames in os.walk(PKG):
    dirnames.sort()
    for f in sorted(filenames):
        p = os.path.join(dirpath, f)
        files.append(os.path.relpath(p, PKG).replace("\\", "/"))
files.sort()

lines.append("== 包内文件 %d 个 ==" % len(files))
for f in files:
    lines.append("  " + f)

# 排除断言
BAN = [
    (r"(^|/)impl/", "Gowin 工程中间目录 impl/"),
    (r"__pycache__", "python 缓存"),
    (r"(^|/)report/", "技术文档目录（META 里有代写备注，绝不能进包）"),
    (r"(^|/)tmp_frames/", "手机原图素材"),
    (r"VID_\d+_8K", "8K 演示原片"),
    (r"b5[68]_|b6[67]_", "历史码流 b56/b58/b66/b67"),
    (r"\.rar$", "压缩包自嵌套"),
    (r"\.mp4$", "视频文件"),
    (r"\.pdf$", "PDF 文件"),
]
lines.append("")
lines.append("== 排除断言 ==")
bad = 0
for pat, why in BAN:
    hits = [f for f in files if re.search(pat, f)]
    bad += len(hits)
    lines.append("%-4s %-46s 命中 %d  %s" % ("FAIL" if hits else "ok", why, len(hits), hits[:4]))

# 按 .gprj 反查编译清单
lines.append("")
lines.append("== .gprj 编译清单反查 ==")
gprj = [f for f in files if f.endswith(".gprj")]
lines.append("包内 gprj: %s" % gprj)
for g in gprj:
    gp = os.path.join(PKG, g.replace("/", os.sep))
    try:
        tree = ET.parse(gp)
    except Exception as e:
        lines.append("  !! 解析 %s 失败: %s" % (g, e))
        continue
    gdir = os.path.dirname(g)
    refs = []
    for el in tree.iter("File"):
        nm = el.attrib.get("path")
        en = el.attrib.get("enable", "1")
        if nm:
            refs.append((nm, en))
    miss = []
    for r_, en in refs:
        rel = os.path.normpath(os.path.join(gdir, r_)).replace("\\", "/")
        if rel not in files:
            miss.append((r_, rel, en))
    lines.append("%s: 清单条目 %d，包内缺 %d" % (g, len(refs), len(miss)))
    for r_, rel, en in miss:
        lines.append("   缺(enable=%s)  %-52s -> %s" % (en, r_, rel))

with open(os.path.join(ROOT, "pkg_check.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
print("files=%d ban_hits=%d" % (len(files), bad))
