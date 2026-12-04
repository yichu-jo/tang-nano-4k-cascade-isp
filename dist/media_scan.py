# -*- coding: utf-8 -*-
"""补查：C 盘根目录/常见目录里的大文件与视频原片，以及 D 盘是否已有同名内容。"""
import os, hashlib

def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

roots = ["C:/Users/23151", "C:/Users/23151/Desktop", "C:/Users/23151/Downloads",
         "C:/Users/23151/Videos", "C:/Users/23151/Pictures", "C:/Users/23151/Documents",
         "C:/Users/23151/.qoder-cn"]
SKIP_DIR = {"AppData", "node_modules", ".git", "__pycache__"}
out = []
seen = set()
for r in roots:
    if not os.path.isdir(r):
        continue
    top = r == "C:/Users/23151"
    if top:
        entries = [os.path.join(r, n) for n in os.listdir(r)]
        for p in entries:
            if os.path.isfile(p):
                out.append("根目录散文件  %12d B  %s" % (os.path.getsize(p), p))
        continue
    for dp, dns, fns in os.walk(r):
        dns[:] = [d for d in dns if d not in SKIP_DIR]
        depth = os.path.relpath(dp, r).count(os.sep)
        if depth > 3:
            dns[:] = []
        for fn in fns:
            low = fn.lower()
            if low.endswith((".mp4", ".mov", ".avi", ".mkv")) or "8k" in low or low.startswith("vid_"):
                p = os.path.join(dp, fn).replace("\\", "/")
                if p in seen:
                    continue
                seen.add(p)
                try:
                    out.append("视频类      %12d B  %s" % (os.path.getsize(p), p))
                except OSError:
                    pass

# D 盘里所有 >50 MB 的文件，看原片在哪
big = []
for dp, dns, fns in os.walk("D:/qoderproject/qiansai"):
    dns[:] = [d for d in dns if d not in SKIP_DIR]
    for fn in fns:
        p = os.path.join(dp, fn)
        try:
            s = os.path.getsize(p)
        except OSError:
            continue
        if s > 50 * 1024 * 1024:
            big.append((s, "D 盘 >50MB  %12d B  %s" % (s, p.replace("\\", "/"))))

open("dist/media_scan.txt", "w", encoding="utf-8").write(
    "\n".join(out) + "\n\n" + "\n".join(t for _, t in sorted(big, key=lambda x: -x[0])) + "\n")
print(len(out), "c-media", len(big), "d-big")
