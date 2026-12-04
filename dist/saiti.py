# -*- coding: utf-8 -*-
"""按文件名搜"赛题/嵌赛/59054"，看 C 盘是否还有漏网的项目文件；顺带看 ~$赛题.docx 指向谁。"""
import os

ROOTS = ["C:/Users/23151/Desktop", "C:/Users/23151/Downloads", "C:/Users/23151/Documents",
         "C:/Users/23151/Pictures", "C:/Users/23151/Videos", "D:/qoderproject/qiansai"]
KEY = ["赛题", "嵌赛", "59054", "qiansai", "tangnano", "TangNano", "GW1N", "m3_live"]
SKIP = {"AppData", "node_modules", "__pycache__", ".git"}
hits = []
for r in ROOTS:
    if not os.path.isdir(r):
        continue
    for dp, dns, fns in os.walk(r):
        dns[:] = [d for d in dns if d not in SKIP]
        for fn in fns:
            if any(k.lower() in fn.lower() for k in KEY):
                p = os.path.join(dp, fn)
                try:
                    hits.append("%12d B  %s" % (os.path.getsize(p), p.replace("\\", "/")))
                except OSError:
                    hits.append("        ERR  %s" % p)
# 那个锁文件里记的是谁
lock = "C:/Users/23151/Desktop/~$赛题.docx"
note = ""
if os.path.isfile(lock):
    raw = open(lock, "rb").read()
    note = " ".join(repr(x) for x in raw[:80])
open("dist/saiti.txt", "w", encoding="utf-8").write(
    "\n".join(hits) + "\n\n~$赛题.docx 原始字节：%s\n" % note)
print(len(hits), "hits")
