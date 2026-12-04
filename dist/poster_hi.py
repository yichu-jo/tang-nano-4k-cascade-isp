# -*- coding: utf-8 -*-
"""按整幅比例定位，抽原始分辨率局部：串口曲线截图、系统框图、创新点行、指标表。"""
import os

from PIL import Image

SRC = r"D:\qoderproject\qiansai\report\poster\from_pdf_A1.jpg"
OUTD = r"D:\qoderproject\qiansai\report\poster\qc"
im = Image.open(SRC)
W, H = im.size
Z = {"curve": (0.49, 0.595, 0.98, 0.70),      # 串口曲线那张截图
     "diagram": (0.02, 0.13, 0.65, 0.245),    # 系统框图
     "innov": (0.0, 0.855, 1.0, 0.955),       # 创新点五张卡
     "table": (0.0, 0.70, 1.0, 0.86),         # 指标表
     "badges": (0.0, 0.055, 1.0, 0.115)}      # 头部五个徽标
for k, (a, b, c, d) in Z.items():
    crop = im.crop((int(W * a), int(H * b), int(W * c), int(H * d)))
    if crop.width > 2000:                     # 只按需要限宽，尽量保留可读性
        s = 2000 / crop.width
        crop = crop.resize((2000, int(crop.height * s)))
    crop.save(os.path.join(OUTD, "hi_%s.jpg" % k), quality=92)
    print(k, crop.size)
