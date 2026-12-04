# -*- coding: utf-8 -*-
"""海报终检：格式与体积是否合规、页面尺寸、字体是否内嵌、文字与文档口径、匿名。

    D:/python/python.exe dist/check_poster.py
结果写 dist/poster_check.txt（GBK 控制台不能直接印中文）。
"""
import io
import os
import re
import zlib

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTTextLine
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdfparser import PDFParser
from pdfminer.pdfdocument import PDFDocument

DESKTOP = r"C:\Users\23151\Desktop"
POSTERS = ["嵌赛作品海报-FPGA实时图像预处理加速系统.pdf",
           "嵌赛作品海报-A3后备版.pdf"]
DOC = r"D:\qoderproject\qiansai\report\技术文档_v1.pdf"
OUT = r"D:\qoderproject\qiansai\dist\poster_check.txt"
BAN = re.compile(r"大学|学院|学校|实验室|指导教师|指导老师")

L = []
w = L.append


def raw_structure(p):
    b = open(p, "rb").read()
    head = b[:9].decode("latin1")
    pages = len(re.findall(rb"/Type\s*/Page[^s]", b))
    counts = [int(x) for x in re.findall(rb"/Count\s+(\d+)", b)]
    boxes = re.findall(rb"/MediaBox\s*\[([^\]]*)\]", b)
    fonts = set(re.findall(rb"/BaseFont\s*/([A-Za-z0-9+\-_.]+)", b))
    emb2 = len(re.findall(rb"/FontFile2", b))
    emb3 = len(re.findall(rb"/FontFile3", b))
    emb1 = len(re.findall(rb"/FontFile\b", b))
    imgs = re.findall(rb"/Subtype\s*/Image[^>]*?/Width\s+(\d+)[^>]*?/Height\s+(\d+)", b, re.S)
    return head, pages, counts, boxes, fonts, (emb1, emb2, emb3), imgs, b


def text_of(p):
    buf = io.StringIO()
    for page in extract_pages(p):
        for el in page:
            if isinstance(el, LTTextLine):
                s = el.get_text().strip()
                if s:
                    buf.write(s + "\n")
            else:
                for c in getattr(el, "iter", lambda: [])():
                    if isinstance(c, LTChar):
                        pass
    return buf.getvalue()


doc_txt = text_of(DOC)
num_set = set(re.findall(r"\d[\d,.]*", doc_txt))

for name in POSTERS:
    p = os.path.join(DESKTOP, name)
    if not os.path.exists(p):
        w("!! 缺文件 %s" % p)
        continue
    sz = os.path.getsize(p)
    head, pages, counts, boxes, fonts, emb, imgs, b = raw_structure(p)
    w("=" * 78)
    w("【%s】" % name)
    w("  体积 %s B (%.2f MB)  限 50 MB => %s" % (sz, sz / 1048576, "PASS" if sz <= 50 * 1048576 else "FAIL"))
    w("  文件头 %r  EOF标记 %s  %%PDF-1.4 起 %s"
      % (head, b"%%EOF" in b[-2048:], b.startswith(b"%PDF-1.4")))
    w("  页面对象 %d  /Count %s  => 应为 1 页 %s" % (pages, counts, "PASS" if pages == 1 else "要看"))
    for bx in boxes:
        vals = [float(x) for x in bx.split()]
        if len(vals) == 4:
            wd, ht = vals[2] - vals[0], vals[3] - vals[1]
            w("  MediaBox %s => %.2f x %.2f pt = %.1f x %.1f cm = %.1f x %.1f 英寸"
              % (bx.decode(), wd, ht, wd / 72 * 2.54, ht / 72 * 2.54, wd / 72, ht / 72))
    w("  字体 %d 种，内嵌 FontFile2/3/1 = %d/%d/%d（0 内嵌=换机替换字形）"
      % (len(fonts), emb[1], emb[2], emb[0]))
    w("    %s" % ", ".join(sorted(f.decode() for f in fonts)[:12]))
    if imgs:
        for wd, ht in imgs[:14]:
            w("  位图 %s x %s px" % (wd.decode(), ht.decode()))
        w("  位图共 %d 张" % len(imgs))
    t = text_of(p)
    w("  文本层行数 %d，字符数 %d" % (len(t.splitlines()), len(t)))
    hits = BAN.findall(t)
    w("  匿名扫描（校名/导师字样）：%s" % ("PASS 0 处" if not hits else "FAIL %s" % hits))
    for m in ["邮箱", "手机号"]:
        pass
    mail = re.findall(r"[\w.+-]+@[\w-]+\.\w+", t)
    phone = re.findall(r"1[3-9]\d{9}", t)
    w("  邮箱 %s  手机号 %s" % (mail or "0", phone or "0"))
    open(os.path.join(r"D:\qoderproject\qiansai\dist",
                      "poster_text_%s.txt" % ("A1" if "A3" not in name else "A3")),
         "w", encoding="utf-8").write(t)

# 海报里的数字能不能在技术文档里找到同一写法
w("=" * 78)
w("【海报数字 vs 技术文档】把海报文本里出现的每个数拿去文档全文找同串写法")
for name in POSTERS:
    tag = "A3" if "A3" in name else "A1"
    t = open(os.path.join(r"D:\qoderproject\qiansai\dist", "poster_text_%s.txt" % tag),
             encoding="utf-8").read()
    nums = [x for x in re.findall(r"\d[\d.,/]*", t) if len(x) >= 2]
    uniq = sorted(set(nums), key=lambda s: (-len(s), s))
    missing = [x for x in uniq if x not in doc_txt and x.replace(",", "") not in doc_txt]
    w("  %s 独立数字串 %d 个（长度≥2），文档里找不到同串的：%s" % (tag, len(uniq), missing or "无"))
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(L) + "\n")
print("done", len(L))
