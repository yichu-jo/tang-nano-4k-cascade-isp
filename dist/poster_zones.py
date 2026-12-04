# -*- coding: utf-8 -*-
"""把桌面海报 PDF 内嵌位图切成 overview + 关键局部，供目视检查排版与文字。"""
import os

from PIL import Image

SRC = r"D:\qoderproject\qiansai\report\poster\from_pdf_A1.jpg"
OUTD = r"D:\qoderproject\qiansai\report\poster\qc"
os.makedirs(OUTD, exist_ok=True)
im = Image.open(SRC)
W, H = im.size
print(W, H)

# 整幅缩到 1000 宽看版式
ov = im.copy()
ov.resize((1000, int(H * 1000 / W))).save(os.path.join(OUTD, "ov_all.jpg"), quality=88)

# 按纵向比例切六条，每条保留原始横向分辨率并限宽 1500
zones = {"z1_header": (0.00, 0.115), "z2_sys": (0.115, 0.245), "z3_algo": (0.245, 0.42),
         "z3b_algo": (0.42, 0.50), "z4_interact": (0.50, 0.625), "z5_table": (0.625, 0.755),
         "z6_innov": (0.755, 0.90), "z7_foot": (0.90, 1.0)}
for name, (a, b) in zones.items():
    box = (0, int(H * a), W, int(H * b))
    c = im.crop(box)
    sc = min(1.0, 1500 / c.width)
    if sc < 1.0:
        c = c.resize((int(c.width * sc), int(c.height * sc)))
    c.save(os.path.join(OUTD, name + ".jpg"), quality=90)
    print(name, c.size)
