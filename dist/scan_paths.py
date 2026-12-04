# -*- coding: utf-8 -*-
"""复查包内是否残留别人的绝对路径 / 第三方构建报告。"""
import os

Y = r"D:\qoderproject\qiansai\dist\_y"
PATS = ["schoolwork", "F:\\", "f:\\", "C:\\Users", "23151", "D:\\qoderproject"]
out = []
n = 0
for dp, dn, fn in os.walk(Y):
    dn.sort()
    for f in sorted(fn):
        p = os.path.join(dp, f)
        n += 1
        try:
            s = open(p, "rb").read().decode("utf-8", "replace")
        except Exception:
            continue
        found = [q for q in PATS if q in s]
        if found:
            out.append("%-72s %s" % (os.path.relpath(p, Y).replace("\\", "/"), found))

lines = ["包内文件 %d 个" % n, "", "命中别人/本机绝对路径的文件（按路径种类）："]
lines += out or ["  无"]
lines.append("")
lines.append("xmebius 目录内容：")
for dp, dn, fn in os.walk(os.path.join(Y, "prj", "m3_camera", "src", "xmebius")):
    for f in sorted(fn):
        lines.append("  " + os.path.relpath(os.path.join(dp, f), Y).replace("\\", "/"))
with open(r"D:\qoderproject\qiansai\dist\scan_paths.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
print("done", n, len(out))
