# -*- coding: utf-8 -*-
"""把报名表格两个照片格子的选件复制到桌面 报名照片/，文件名直接标到格子上。"""
import os, shutil, hashlib
from PIL import Image

DESK = "C:/Users/23151/Desktop"
DST = os.path.join(DESK, "报名照片")
os.makedirs(DST, exist_ok=True)

PICKS = [
    ("report/figs/fig2_3_overall.jpg", "作品全貌图.jpg"),
    ("report/figs/fig3_1_camera.jpg", "开发板照片1-正面带摄像头.jpg"),
    ("report/figs/fig3_2_back.jpg", "开发板照片2-背面标签.jpg"),
    ("report/work/143.jpg", "开发板照片3-裸板排针面.jpg"),
    ("report/work/144.jpg", "开发板照片4-裸板底面.jpg"),
]

lines = []
for src, name in PICKS:
    dst = os.path.join(DST, name)
    shutil.copy2(src, dst)
    im = Image.open(dst)
    size = os.path.getsize(dst)
    md5 = hashlib.md5(open(dst, "rb").read()).hexdigest()
    assert im.format == "JPEG", name
    assert size <= 10 * 1024 * 1024, name
    assert not im.getexif(), name
    lines.append("%-32s %-5s %dx%-5d %9d B  exif=无  md5=%s" % (
        name, im.format, im.width, im.height, size, md5))

lines.append("")
lines.append("目录：%s  （%d 个文件）" % (DST, len(os.listdir(DST))))
lines.append("其他内容：%s" % ", ".join(sorted(os.listdir(DST))))
open("dist/photos_staged.txt", "w", encoding="utf-8").write("\n".join(lines))
print("staged", len(PICKS))
