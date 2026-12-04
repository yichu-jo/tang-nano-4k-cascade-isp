import io
import re
import zipfile
from collections import Counter

PROJ = "D:/qoderproject/qiansai"
PDF = PROJ + "/" + u"\u6280\u672f\u6587\u6863_v1.pdf"
DOCX = PROJ + "/report/" + u"\u6280\u672f\u6587\u6863_v1.docx"
OUT = PROJ + "/dist/final_v3.txt"

raw = io.open(PDF, "rb").read().decode("latin-1", "replace")
lines = []


def w(s):
    lines.append(s)


# ---------- page / media boxes ----------
mbs = re.findall(r"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)", raw)
sizes = sorted(set((round(float(b[2]) - float(b[0]), 1), round(float(b[3]) - float(b[1]), 1)) for b in mbs))
w("MediaBox count=%d distinct sizes=%s" % (len(mbs), sizes))

# ---------- docx text via proper w:t extraction ----------
zz = zipfile.ZipFile(DOCX)
xml = zz.read("word/document.xml").decode("utf-8")
ts = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", xml, re.S)
txt = "".join(ts)
for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
    txt = txt.replace(a, b)
# headers/footers of the docx (page number fields live there)
side = ""
for n in zz.namelist():
    if n.startswith("word/header") or n.startswith("word/footer"):
        for t in re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", zz.read(n).decode("utf-8"), re.S):
            side += t
w("docx body w:t chars=%d   header/footer chars=%r" % (len(txt), side[:60]))

pdf_txt = raw  # compare against a raw-byte view as well as extracted text below
from pdfminer.high_level import extract_pages
parts = []
for elems in extract_pages(PDF):
    buf = []
    for e in elems:
        get = getattr(e, "get_text", None)
        if callable(get):
            buf.append(get())
    parts.append("".join(buf))
pdf_ns = re.sub(r"\s+", "", "".join(parts))
docx_ns = re.sub(r"\s+", "", txt)

missing = Counter(docx_ns) - Counter(pdf_ns)
extra = Counter(pdf_ns) - Counter(docx_ns)
w("")
w("docx(no-ws)=%d  pdf(no-ws)=%d  net=%d" % (len(docx_ns), len(pdf_ns), len(pdf_ns) - len(docx_ns)))
w("CJK+chars present in docx but MISSING from pdf: %d  %r" % (sum(missing.values()), "".join(missing.elements())))
w("chars in pdf but not in docx body (=headers/page numbers): %d  %r" % (sum(extra.values()), "".join(extra.elements())))

# sentence-level spot checks
for k in [u"963 \u5904", u"\u4e0d\u662f\u8bbe\u8ba1\u4e22\u5e27", u"\u6807\u5fd7\u683c", u"106 kbps", u"build 68"]:
    w("PDF contains %-22r %s" % (k, k in pdf_ns))

# ---------- fonts ----------
objs = re.findall(r"(\d+)\s+0\s+obj(.*?)endobj", raw, re.S)
fd = {}
fonts = {}
for num, body in objs:
    b = re.sub(r"\s+", "", body)
    if "/Type/FontDescriptor" in b:
        fd[num] = b
    if "/Type/Font" in b:
        fonts[num] = b
withfile = {n: b for n, b in fd.items() if "FontFile" in b}
w("")
w("FontDescriptor=%d  embedded(FontFile*)=%d  NOT embedded=%s"
  % (len(fd), len(withfile), sorted(set(fd) - set(withfile))))
# resolve Type0 descendants so a wrapper is not judged by itself
t0 = [n for n, b in fonts.items() if "/Subtype/Type0" in b]
w("Type0 fonts=%d" % len(t0))
for n, b in sorted(fonts.items()):
    m = re.search(r"/BaseFont/([A-Za-z0-9+\-_.]+)", b)
    nm = m.group(1) if m else "?"
    emb = "EMBED" if ("FontFile" in b) else "none "
    w("  font obj %-4s %s %s %s" % (n, emb, nm, "Type0" if "/Subtype/Type0" in b else ""))
w("")
w("names in docx that look like fonts: %s" % sorted(set(re.findall(r"/BaseFont/([A-Za-z0-9+\-_]+)", raw)))[:12])

io.open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("written", len(lines))
