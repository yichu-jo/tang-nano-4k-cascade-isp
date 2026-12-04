# -*- coding: utf-8 -*-
"""从 photo_inventory.txt 里剔掉抽帧垃圾，只看真正的照片候选。"""
import re

SKIP = re.compile(r"tmp_frames|[\\/]qc[\\/]|[\\/]frames[\\/]|[\\/]_x[\\/]|measure|from_pdf|preview\.jpg")
lines = open("dist/photo_inventory.txt", encoding="utf-8").read().splitlines()
keep = [l for l in lines if not SKIP.search(l)]
with open("dist/photo_candidates.txt", "w", encoding="utf-8") as f:
    f.write("%d / %d 张候选\n" % (len(keep), len(lines)))
    f.write("\n".join(keep))
print(len(keep))
