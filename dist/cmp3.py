import os
import re
import hashlib
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTTextContainer, LTImage, LTFigure, LTChar, LTAnno
from pdfminer.pdfparser import PDFParser
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfpage import PDFPage
from pdfminer.pdftypes import resolve1

PROJ = r"D:/qoderproject/qiansai"
NEWF = os.path.join(PROJ, "report", "技术文档_v1(1).pdf")
OLDF = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")
HAN = re.compile(r"[一-鿿]")


def walk(objs):
    """递归展开 LTFigure，返回 (文本, 图对象列表)"""
    text = []
    imgs = []
    for o in objs:
        if isinstance(o, LTFigure):
            t, im = walk(o)
            text.append(t)
            imgs.extend(im)
        elif isinstance(o, LTImage):
            imgs.append(o)
        elif isinstance(o, LTTextContainer):
            text.append(o.get_text())
        else:
            g = getattr(o, "get_text", None)
            if callable(g):
                try:
                    text.append(g())
                except Exception:
                    pass
    return "".join(text), imgs


def page_report(path):
    per = []
    fonts = set()
    for page in extract_pages(path):
        t, imgs = walk(page)
        per.append({"han": len(HAN.findall(t)), "imgs": [(i.width, i.height) for i in imgs]})
    with open(path, "rb") as fh:
        doc = PDFDocument(PDFParser(fh))
        for pg in PDFPage.get_pages(fh, check_extractable=False):
            res = resolve1(pg.resources) or {}
            for f in (res.get("Font") or {}).values():
                fo = resolve1(f)
                try:
                    bf = resolve1(fo.get("BaseFont"))
                    fonts.add(bf.decode("latin-1") if isinstance(bf, bytes) else str(bf))
                except Exception:
                    pass
    return per, fonts


lines = []
a, fa = page_report(OLDF)
b, fb = page_report(NEWF)
lines.append("=== 每页图片对象（宽×高，页面上实际放了几张图）===")
ia = sum(len(p["imgs"]) for p in a)
ib = sum(len(p["imgs"]) for p in b)
for i in range(max(len(a), len(b))):
    xa = a[i]["imgs"] if i < len(a) else []
    xb = b[i]["imgs"] if i < len(b) else []
    mark = "" if sorted(xa) == sorted(xb) else "   <== 不一致"
    lines.append("p%-3d 旧 %d 张 %s | 新 %d 张 %s%s" % (i + 1, len(xa), xa, len(xb), xb, mark))
lines.append("")
lines.append("图片对象合计：旧 %d 张 / 新 %d 张" % (ia, ib))
sa = {}
sb = {}
for p in a:
    for w, h in p["imgs"]:
        sa[(w, h)] = sa.get((w, h), 0) + 1
for p in b:
    for w, h in p["imgs"]:
        sb[(w, h)] = sb.get((w, h), 0) + 1
lines.append("")
lines.append("按尺寸归类：")
for k in sorted(set(list(sa.keys()) + list(sb.keys()))):
    lines.append("  %-14s 旧 %d / 新 %d %s" % ("%dx%d" % k, sa.get(k, 0), sb.get(k, 0),
                                             "" if sa.get(k, 0) == sb.get(k, 0) else "<== 差"))

lines.append("")
lines.append("=== 字体 ===")
lines.append("旧版字体 %d 个：" % len(fa))
for f in sorted(fa):
    lines.append("   " + f)
lines.append("新版字体 %d 个：" % len(fb))
for f in sorted(fb):
    lines.append("   " + f)
lines.append("只在旧版出现：%s" % sorted(fa - fb))
lines.append("只在新版出现：%s" % sorted(fb - fa))

open(os.path.join(PROJ, "dist", "cmp3.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("done")
