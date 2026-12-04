# -*- coding: utf-8 -*-
"""扫代码包解出来的每一个文件：匿名性、隐私、以及"不该被裁判看到"的字样。

用法：D:/python/python.exe dist/scan_pkg.py
"""
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(ROOT, "_x")

PATS = [
    ("学校身份", r"大学|学院|学校|实验室|课题組|课题组|社团"),
    ("导师/个人", r"指导老师|指导教师|导师|教授|副教授|讲师"),
    ("个人信息", r"姓名|学号|手机号|身份证"),
    ("本机用户名", r"23151|C:\\+Users|/Users/|/home/"),
    ("邮箱", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ("代写/包装措辞", r"代写|找人写|润色|枪手|不知情的第三方"),
    ("绝对盘符路径", r"[A-Za-z]:\\\\?[A-Za-z0-9_$.\\ /-]{4,}"),
    ("QQ/微信群号样式", r"群号|加群|QQ[:：]?\s*\d{5,}"),
    ("被删掉的旧素材线索", r"待删|勿交|内部备注|TODO 删"),
]

text_ext = (".v", ".vh", ".sv", ".cst", ".sdc", ".tcl", ".py", ".md", ".log", ".txt",
            ".csv", ".xml", ".json", ".js", ".sh", ".ipc", ".mod", ".user", ".gprj",
            ".rpt", ".html", ".ini", ".cfg", ".mem", ".hex")

hits = {name: [] for name, _ in PATS}
n_text = n_bin = 0
skipped = []

for dirpath, dirnames, filenames in os.walk(PKG):
    dirnames.sort()
    for f in sorted(filenames):
        p = os.path.join(dirpath, f)
        rel = os.path.relpath(p, PKG).replace("\\", "/")
        ext = os.path.splitext(f)[1].lower()
        raw = open(p, "rb").read()
        if ext not in text_ext and not raw[:400].startswith(b"#!"):
            n_bin += 1
            skipped.append((rel, len(raw), raw[:8].hex()))
            continue
        n_text += 1
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                s = raw.decode("gbk")
            except UnicodeDecodeError:
                s = raw.decode("utf-8", "replace")
        for name, pat in PATS:
            for m in re.finditer(pat, s):
                ln = s.count("\n", 0, m.start()) + 1
                frag = s[max(0, m.start() - 45):m.end() + 45].replace("\n", " ")
                hits[name].append("%s:%d  …%s…" % (rel, ln, frag))

out = []
out.append("文本文件 %d 个，二进制 %d 个" % (n_text, n_bin))
out.append("")
for name, _ in PATS:
    h = hits[name]
    out.append("== %s：%d 处 ==" % (name, len(h)))
    for x in h[:40]:
        out.append("   " + x)
    if len(h) > 40:
        out.append("   …另有 %d 处同类" % (len(h) - 40))
    out.append("")
out.append("== 未扫的二进制文件（按扩展名跳过）==")
for rel, sz, head in skipped:
    out.append("   %-58s %8d  magic=%s" % (rel, sz, head))

with open(os.path.join(ROOT, "pkg_scan.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
print("text=%d bin=%d hits=%s" % (n_text, n_bin, {k: len(v) for k, v in hits.items()}))
