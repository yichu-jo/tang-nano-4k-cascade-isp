import os
import re
import time
import hashlib
from collections import Counter

import docx as docxmod
from pdfminer.high_level import extract_pages

PROJ = "D:/qoderproject/qiansai"
SUB_DIR = PROJ + "/提交件"
LIST = SUB_DIR + "/清单.txt"
DOC_PDF = PROJ + "/report/技术文档_v1.pdf"
DOC_DOCX = PROJ + "/report/技术文档_v1.docx"
DOC_MD = PROJ + "/report/技术文档草稿_v1.md"
OUT = PROJ + "/dist/final_check.txt"

BANNED = ["大学", "学院", "学校", "姓名", "学号", "指导老师", "导师"]
L = []


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cjk(s):
    return len(re.findall(r"[\u4e00-\u9fff]", s))


def norm(s):
    return re.sub(r"\s+", "", s)


def pdf_joined(path):
    parts = []
    for elems in extract_pages(path):
        buf = []
        for e in elems:
            get = getattr(e, "get_text", None)
            if callable(get):
                buf.append(get())
        parts.append("".join(buf))
    return "".join(parts)


def docx_joined(path):
    d = docxmod.Document(path)
    buf = []
    for p in d.paragraphs:
        buf.append(p.text)
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                buf.append(cell.text)
    return "\n".join(buf)


def md_joined(path):
    txt = open(path, encoding="utf-8").read()
    txt = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", txt)
    txt = re.sub(r"`([^`]*)`", r"\1", txt)
    txt = re.sub(r"[#*_>-]", "", txt)
    txt = "\n".join([l for l in txt.split("\n") if not re.match(r"\s*\|[-\s:|]+\|\s*$", l)])
    return txt


L.append("嵌赛59054 提交件终检 " + time.strftime("%Y-%m-%d %H:%M:%S"))
L.append("")

# 1 清单一致性
L.append("== 1 清单逐条与磁盘比对 ==")
listed = []
pat = re.compile(r"^(\S+\.(?:pdf|rar|mp4|jpg))\s+([\d,]+)\s+B\s+md5=([0-9a-f]{32})\s+链接数=(\d+)", re.M)
for m in pat.finditer(open(LIST, encoding="utf-8").read()):
    listed.append((m.group(1), int(m.group(2).replace(",", "")), m.group(3), int(m.group(4))))
for rel, size, want_md5, want_link in listed:
    p = PROJ + "/" + rel
    if not os.path.isfile(p):
        L.append("FAIL 缺失 " + rel)
        continue
    st = os.stat(p)
    got = md5(p)
    ok = got == want_md5 and st.st_size == size and st.st_nlink == want_link
    L.append("%s %s 字节=%d/%d md5=%s 链接=%d/%d" % (
        "PASS" if ok else "FAIL", rel, st.st_size, size, got[:12], st.st_nlink, want_link))
L.append("清单条目数=%d" % len(listed))

# 2 目录孤儿
L.append("")
L.append("== 2 提交件目录里的孤儿（未登记）==")
listed_names = set(x[0].split("/")[-1] for x in listed)
orphans = []
for root, dirs, files in os.walk(SUB_DIR):
    for fn in files:
        if fn == "清单.txt":
            continue
        full = os.path.join(root, fn)
        rel_tail = full[len(PROJ) + 1:].replace("\\", "/")
        if fn not in listed_names:
            orphans.append((rel_tail, os.path.getsize(full)))
for rel, size in orphans:
    L.append("未登记: %s  %d B" % (rel, size))
if not orphans:
    L.append("(无)")

# 3 三形态同源
L.append("")
L.append("== 3 md / docx / PDF 三形态同源 ==")
jm, jd, jp = md_joined(DOC_MD), docx_joined(DOC_DOCX), pdf_joined(DOC_PDF)
cm, cd, cp = Counter(norm(jm)), Counter(norm(jd)), Counter(norm(jp))
L.append("汉字数: md=%d docx=%d pdf=%d" % (cjk(jm), cjk(jd), cjk(jp)))
L.append("净字符(去空白): md=%d docx=%d pdf=%d" % (sum(cm.values()), sum(cd.values()), sum(cp.values())))
L.append("pdf-docx 汉字差 = %d" % (cjk(jp) - cjk(jd)))
L.append("docx-md 汉字差 = %d" % (cjk(jd) - cjk(jm)))
L.append("pdf独有汉字 = %r" % "".join(sorted((cp - cm).elements()))[:80])
L.append("md独有但pdf没有 = %r" % "".join(sorted((cm - cp).elements()))[:80])

# 4 匿名扫描
L.append("")
L.append("== 4 匿名/违规词扫描（md + docx + PDF）==")
for w in BANNED:
    hits = []
    for tag, blob in (("md", norm(jm)), ("docx", norm(jd)), ("pdf", norm(jp))):
        if w in blob:
            hits.append("%s:%d" % (tag, blob.count(w)))
    L.append("%s  %s" % (("PASS" if not hits else "HIT"), (w + " " + ",".join(hits)) if hits else (w + " 0命中")))
raw = open(DOC_PDF, "rb").read().decode("latin-1", "replace")
m2 = re.search(r"/Author\s*\(([^)]*)\)", raw)
au = (m2.group(1) if m2 else "").replace("\x00", "")
L.append("PDF元数据Author原始值=%r （与旧版一致即未新增身份）" % au)

# 5 体积与图数
L.append("")
L.append("== 5 体积/图形/结构 ==")
d = docxmod.Document(DOC_DOCX)
nimg = len([r for r in d.part.rels.values() if "image" in r.reltype])
L.append("docx: 段落=%d 表=%d 内嵌图=%d 字节=%d" % (len(d.paragraphs), len(d.tables), nimg, os.path.getsize(DOC_DOCX)))
L.append("pdf: 页=%d 字节=%d 图像XObject=%d" % (
    sum(1 for _ in extract_pages(DOC_PDF)), os.path.getsize(DOC_PDF),
    len(re.findall(r"/Subtype\s*/Image", raw))))
for rel, size, want_md5, want_link in listed:
    p = PROJ + "/" + rel
    if os.path.isfile(p):
        ext = p.rsplit(".", 1)[-1].lower()
        lim = 50 * 1024 * 1024 if ext in ("pdf", "jpg") else 200 * 1024 * 1024
        if ext == "mp4":
            lim = 300 * 1024 * 1024
        L.append("%s  %s  %d B / 限 %d B" % ("PASS" if size < lim else "FAIL", rel, size, lim))

open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
print("written ok")
