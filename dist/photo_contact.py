# -*- coding: utf-8 -*-
"""把候选实拍照片拼成带文件名的联络表，一次看全。"""
import os, glob
from PIL import Image, ImageDraw, ImageFont

SRC = ["report/figs/fig2_2_hookup.jpg", "report/figs/fig2_3_overall.jpg",
       "report/figs/fig3_1_camera.jpg", "report/figs/fig3_2_back.jpg",
       "微信图片_20261031200429_194_11.jpg"]
SRC += sorted(glob.glob("report/work/*.jpg"))
SRC = sorted(set(SRC))

CELL_W, TH = 420, 34
COLS = 5
rows = (len(SRC) + COLS - 1) // COLS
sheet = Image.new("RGB", (COLS * CELL_W, rows * (CELL_W * 3 // 4 + TH)), (245, 245, 245))
d = ImageDraw.Draw(sheet)
f = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)

for i, p in enumerate(SRC):
    im = Image.open(p).convert("RGB")
    w = CELL_W
    h = int(im.height * w / im.width)
    im = im.resize((w, min(h, CELL_W * 3 // 4)), Image.LANCZOS)
    cx, cy = (i % COLS) * CELL_W, (i // COLS) * (CELL_W * 3 // 4 + TH)
    sheet.paste(im, (cx, cy + TH))
    d.text((cx + 4, cy + 4), "%d %s %dx%d" % (i, os.path.basename(p), Image.open(p).width, Image.open(p).height),
           font=f, fill=(20, 20, 20))
os.makedirs("report/work/qc", exist_ok=True)
out = "report/work/qc/contact_photos.jpg"
sheet.save(out, quality=82)
print(out, sheet.size, len(SRC), "张")
