import re, os, hashlib
from pdfminer.high_level import extract_pages
from pdfminer.pdfparser import PDFParser
from pdfminer.pdfdocument import PDFDocument

PROJ = r"D:/qoderproject/qiansai"
TARGETS = [("report/技术文档_v1.pdf", os.path.join(PROJ, "report", "技术文档_v1.pdf")),
           ("提交件那份", os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf"))]


def dec(v):
    if isinstance(v, list):
        v = v[0] if v else b""
    if isinstance(v, bytes):
        for enc in ("utf-8", "utf-16", "latin-1"):
            try:
                return v.decode(enc)
            except Exception:
                pass
        return repr(v)
    return str(v)


out = []
for tag, p in TARGETS:
    raw = open(p, "rb").read()
    st = os.stat(p)
    with open(p, "rb") as fh:
        doc = PDFDocument(PDFParser(fh))
    md = {}
    for k in ("Producer", "Creator", "CreationDate", "ModDate", "Title", "Author"):
        try:
            vals = doc.metadata.get(k, [])
            md[k] = dec(vals[0]) if vals else "(无)"
        except Exception as e:
            md[k] = "(解析失败 %s)" % e
    nimg = len(re.findall(rb"/Subtype\s*/Image", raw))
    pages = sum(1 for _ in extract_pages(p))
    out.append("=== %s ===\n路径=%s\n字节=%d  md5=%s  硬链接数=%d\n页数=%d  未压缩计数的 /Image=%d\n"
               "Producer=%s\nCreator=%s\nCreationDate=%s  ModDate=%s\nTitle=%s\nAuthor=%s"
               % (tag, p, st.st_size, hashlib.md5(raw).hexdigest(), st.st_nlink, pages, nimg,
                  md["Producer"], md["Creator"], md["CreationDate"], md["ModDate"], md["Title"], md["Author"]))

open(os.path.join(PROJ, "dist", "pdf_producer.txt"), "w", encoding="utf-8").write("\n\n".join(out) + "\n")
print("ok")
