# -*- coding: utf-8 -*-
"""照片格子的选材核查：与文档四张是否同图、EXIF 里有没有 GPS/机型/时间等可泄露信息。"""
import os, glob, hashlib
from PIL import Image

FOTOS = ["report/figs/fig2_2_hookup.jpg", "report/figs/fig2_3_overall.jpg",
         "report/figs/fig3_1_camera.jpg", "report/figs/fig3_2_back.jpg"]
WORK = sorted(glob.glob("report/work/*.jpg"), key=lambda x: int(os.path.splitext(os.path.basename(x))[0]))

def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()[:10]

def exif(p):
    im = Image.open(p)
    e = im.getexif()
    if not e:
        return "无 EXIF"
    tags = {}
    for k, v in e.items():
        try:
            tags[str(k)] = str(v)[:60]
        except Exception:
            pass
    return tags

out = []
h_map = {}
for p in WORK:
    h_map.setdefault(md5(p), []).append(os.path.basename(p))
out.append("work 内部重复组：%s" % [v for v in h_map.values() if len(v) > 1])

work_hashes = set(h_map)
for p in FOTOS:
    dup = [n for n, hs in h_map.items() if md5(p) in hs for n in [n]]
    out.append("%-34s %s  与 work 同图：%s  EXIF：%s" % (p, md5(p), dup or "无", exif(p)))

out.append("")
out.append("候选裸板/整机照 EXIF 与尺寸：")
for n in ["143", "144", "145", "146", "129", "247"]:
    p = "report/work/%s.jpg" % n
    im = Image.open(p)
    out.append("  %-24s %dx%-5d %8d B  EXIF：%s" % (p, im.width, im.height, os.path.getsize(p), exif(p)))
open("dist/photo_pick.txt", "w", encoding="utf-8").write("\n".join(out))
print("ok")
