# -*- coding: utf-8 -*-
"""只读扫描：C 盘里哪些文件属于本项目，以及 D 盘项目树里是否已有同字节的内容。

判"同内容"用 md5，但先按字节数筛出候选再算哈希，避免去 hash 上千张抽帧图。
"""
import os, hashlib, re

PROJ = "D:/qoderproject/qiansai"
ROOTS = [
    "C:/Users/23151/Desktop",
    "C:/Users/23151/Downloads",
    "C:/Users/23151/Documents",
    "C:/Users/23151/Pictures",
    "C:/Users/23151/Videos",
]
# 命中这些词才算"项目相关"；纯哈希命名的文件靠大小去 D 盘反查
KEY = re.compile(r"嵌赛|59054|qiansai|海报|技术文档|承诺|授权|草稿|转码|报名|TangNano|Tang_Nano|OV5640|HyperRAM|高云|GW1N|嵌入式", re.I)

def md5(p, limit=None):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

# 1) D 盘项目树：按字节数建索引（跳过 .git 之类，不跳过任何东西以保证完整）
d_index = {}
d_total = 0
for dirpath, dirnames, filenames in os.walk(PROJ):
    for fn in filenames:
        p = os.path.join(dirpath, fn)
        try:
            s = os.path.getsize(p)
        except OSError:
            continue
        d_total += 1
        d_index.setdefault(s, []).append(p.replace("\\", "/"))

# 2) C 盘候选
cand, other = [], []
for root in ROOTS:
    if not os.path.isdir(root):
        continue
    for dirpath, dirnames, filenames in os.walk(root):
        for fn in filenames:
            p = os.path.join(dirpath, fn).replace("\\", "/")
            try:
                s = os.path.getsize(p)
            except OSError:
                continue
            if KEY.search(fn):
                cand.append((p, s))
            else:
                other.append((p, s))

lines = ["D 盘项目树文件数：%d" % d_total, ""]
lines.append("=== C 盘命中项目关键词的文件（%d 个）===" % len(cand))
for p, s in sorted(cand, key=lambda r: -r[1]):
    same = []
    for q in d_index.get(s, []):
        try:
            if md5(q) == md5(p):
                same.append(q)
        except OSError:
            pass
    lines.append("%12d B  %s\n            D 盘同内容：%s" % (s, p, "; ".join(same) or "无"))

lines.append("")
lines.append("=== C 盘这些目录里的其他文件（不命中关键词，仅列出供确认，%d 个）===" % len(other))
for p, s in sorted(other, key=lambda r: -r[1]):
    lines.append("%12d B  %s" % (s, p))

open("dist/c_scan.txt", "w", encoding="utf-8").write("\n".join(lines))
print("candidates", len(cand), "others", len(other))
