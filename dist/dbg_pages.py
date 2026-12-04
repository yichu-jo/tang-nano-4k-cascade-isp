import io
import os
import re
from pdfminer.pdfparser import PDFParser
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfinterp import PDFResourceManager, PDFPageInterpreter
from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import LAParams

PROJ = r"D:/qoderproject/qiansai"
BASE = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")


def page_texts(path):
    rsrc = PDFResourceManager()
    laparams = LAParams()
    texts = []
    with open(path, "rb") as fh:
        doc = PDFDocument(PDFParser(fh))
        for page in PDFPage.get_pages(fh, set(), check_pdf=False, doc=doc):
            device = PDFPageAggregator(rsrc, laparams=laparams)
            interp = PDFPageInterpreter(rsrc, device)
            interp.process_page(page)
            layout = device.get_result()
            chunks = []
            for box in layout._objs:
                s = box.__str__() if hasattr(box, "__str__") else ""
                chunks.append(s)
            device.close()
            texts.append("".join(chunks))
    return texts


lines = []
tp = page_texts(BASE)
lines.append("页数=%d" % len(tp))
for i, s in enumerate(tp, 1):
    flat = " ".join(s.split())
    lines.append("p%-3d len=%-5d %s" % (i, len(s), flat[:60]))
open(os.path.join(PROJ, "dist", "dbg_pages.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("ok")
