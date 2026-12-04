# -*- coding: utf-8 -*-
"""海报两项硬核对：
① 海报上每个关键数字串，是否都能在经济文档正文里找到同一写法（逐字，不近似）；
② 把桌面 PDF 里内嵌的那张位图抽出来，确认它就是最终稿（并给出有效 dpi）。

    D:/python/python.exe dist/poster_numbers.py
"""
import os
import re
import zlib

from pdfminer.high_level import extract_text

DOC = r"D:\qoderproject\qiansai\report\技术文档_v1.pdf"
PDFS = [("A1", r"C:\Users\23151\Desktop\嵌赛作品海报-FPGA实时图像预处理加速系统.pdf"),
        ("A3", r"C:\Users\23151\Desktop\嵌赛作品海报-A3后备版.pdf")]
OUT = r"D:\qoderproject\qiansai\dist\poster_numbers.txt"

# 海报上出现的、可能被质疑的每一个数（照 make_poster.py 的字符串抄）
CLAIMS = [
    "15 档", "11 算子", "3 几何变换", "59~61", "2213", "2304", "97%", "10/10",
    "2.5/8", "57%", "79.76", "44.86", "115200", "115384", "3574", "60.3",
    "168.75", "1.69", "4608", "640×480", "800×480", "21.09375", "307200",
    "908", "16 个", "225", "12 档", "build 68", "V1.9.11.03",
]

doc = extract_text(DOC)
doc_n = re.sub(r"\s+", "", doc)
L = ["技术文档正文 %d 字（去空白后 %d）" % (len(doc), len(doc_n)), "",
     "海报关键串 -> 文档里是否有同一写法："]
miss = []
for c in CLAIMS:
    hit_c = c in doc
    hit_n = c.replace(" ", "") in doc_n
    if not (hit_c or hit_n):
        miss.append(c)
    L.append("  %-12s 带空格 %-4s 去空白 %-4s" % (c, hit_c, hit_n))
L.append("")
L.append("文档里找不到的：%s" % (miss or "无"))
L.append("")

for tag, p in PDFS:
    b = open(p, "rb").read()
    # 找第一张 Image XObject，抽流并按需要 inflate
    m = re.search(rb"/Subtype\s*/Image(.*?)stream\r?\n", b, re.S)
    hdr = m.group(1)
    start = m.end()
    e = b.find(b"endstream", start)
    data = b[start:e]
    filt = re.findall(rb"/Filter\s*/(\w+)", hdr)
    wd = int(re.search(rb"/Width\s+(\d+)", hdr).group(1))
    ht = int(re.search(rb"/Height\s+(\d+)", hdr).group(1))
    bpc = re.search(rb"/BitsPerComponent\s+(\d+)", hdr)
    cs = re.search(rb"/ColorSpace\s*/(\w+)", hdr)
    raw = data
    if filt and filt[0] == b"DCTDecode":
        out = os.path.join(r"D:\qoderproject\qiansai\report\poster", "from_pdf_%s.jpg" % tag)
        open(out, "wb").write(data)
        note = "DCTDecode(JPEG) 原样导出 %s" % out
    elif filt and filt[0] == b"FlateDecode":
        raw = zlib.decompress(data)
        note = "FlateDecode 解出 %d B（%d x %d x %s）" % (
            len(raw), wd, ht, bpc.group(1).decode() if bpc else "?")
        out = None
    else:
        note = "滤镜 %s" % filt
    # 有效 dpi
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", b)
    w_pt, h_pt = float(box.group(1)), float(box.group(2))
    L.append("【%s】页面 %.1f x %.1f cm，位图 %d x %d px，色彩 %s => 满幅 %.0f dpi（纵向 %.0f dpi）"
             % (tag, w_pt / 72 * 2.54, h_pt / 72 * 2.54, wd, ht,
                cs.group(1).decode() if cs else "?", wd / (w_pt / 72), ht / (h_pt / 72)))
    L.append("   %s" % note)

with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(L) + "\n")
print("done")
