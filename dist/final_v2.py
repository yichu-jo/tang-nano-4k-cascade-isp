import io
import re
import zipfile
from collections import Counter
from pdfminer.high_level import extract_pages

PROJ = "D:/qoderproject/qiansai"
PDF = PROJ + "/" + u"\u6280\u672f\u6587\u6863_v1.pdf"
DOCX = PROJ + "/report/" + u"\u6280\u672f\u6587\u6863_v1.docx"
OUT = PROJ + "/dist/final_v2.txt"

lines = []


def w(s):
    lines.append(s)


# ---------- 1. pdf text ----------
pages = []
sizes = []
figs = []
for elems in extract_pages(PDF):
    buf = []
    n = 0
    for e in elems:
        get = getattr(e, "get_text", None)
        if callable(get):
            buf.append(get())
        cls = e.__class__.__name__
        if cls == "LTFigure":
            n += 1
            figs.append((len(pages) + 1, tuple(round(v, 1) for v in e.bbox)))
    pages.append("".join(buf))
    mb = getattr(e, "bbox", None)
    if mb:
        sizes.append((round(mb[2] - mb[0], 1), round(mb[3] - mb[1], 1)))

pdf_raw = "".join(pages)
pdf_ns = re.sub(r"\s+", "", pdf_raw)
w("PDF pages=%d  chars(no-ws)=%d" % (len(pages), len(pdf_ns)))
w("PDF page size set=%s" % sorted(set(sizes)))
w("PDF LTFigure total=%d per-page=%s" % (len(figs), [f[0] for f in figs]))
bad = [f for f in figs if f[1][2] - f[1][0] <= 0 or f[1][3] - f[1][1] <= 0]
w("PDF zero/negative-size figures=%s" % bad)
oob = [f for f in figs if f[1][0] < -1 or f[1][1] < -1 or f[1][2] > 597 or f[1][3] > 843]
w("PDF out-of-bounds figures=%s" % oob)

# ---------- 2. docx text ----------
zz = zipfile.ZipFile(DOCX)
names = zz.namelist()
xml = zz.read("word/document.xml").decode("utf-8")
docx_ns = re.sub(r"\s+", "", re.sub("<[^>]+>", "", xml))
w("")
w("DOCX document.xml chars(no-ws)=%d" % len(docx_ns))
missing = Counter(docx_ns) - Counter(pdf_ns)
extra = Counter(pdf_ns) - Counter(docx_ns)
w("docx-in-pdf missing=%d  %r" % (sum(missing.values()), "".join(missing.elements())))
w("pdf-not-in-docx extra=%d  %r" % (sum(extra.values()), "".join(extra.elements())))

# ---------- 3. markers that must be in the new pdf ----------
MARK = ["build 68", "106 kbps", "27 000 000", "0335c8574ec80c709f822b34282bb11e",
        "uart_log_20261027_200126.csv", "963", "8771", "sec_cnt", "41.667", "44.856",
        "reports_b68", "7 442", "3574"]
w("")
for k in MARK:
    w("MARK HIT=%-5s %s" % (str(k in pdf_raw), k))

# ---------- 4. things that must NOT be there ----------
NEG = ["uart_log_20261031", "154043", "161618", "24 \u4efd\u65e5\u5fd7",
       u"\u4e09\u4ef6\u5957", u"\u56db\u4e2a\u5927\u7a7a\u6863", u"\u6807\u5fd7\u5757",
       u"\u4ee3\u5199", u"\u5927\u5b66", u"\u5b66\u9662", u"\u5b66\u6821", u"\u59d3\u540d", u"\u5b66\u53f7",
       u"\u5f85\u8865", u"\u5f85\u62cd", u"\u5f85\u753b", u"\u5f85\u622a", "META", "23151"]
w("")
for k in NEG:
    w("NEG ABSENT=%-5s %s" % (k not in pdf_raw, k))

# ---------- 5. fonts embedded (object-level) ----------
raw = io.open(PDF, "rb").read().decode("latin-1", "replace")
objs = re.findall(r"(\d+)\s+0\s+obj(.*?)endobj", raw, re.S)
font_objs = {}
for num, body in objs:
    if "/Type/Font" in body or "/FontDescriptor" in body:
        font_objs[num] = body
files = set()
for num, body in objs:
    for m in re.finditer(r"/FontFile[123]", body):
        files.add(num)
sub = [n for n, b in font_objs.items() if "/Subtype/FontDescriptor" in b]
have = set(sub) & files
missing_fd = sorted(set(sub) - files, key=int)
w("")
w("FontDescriptor objs=%d  with FontFile=%d  missing=%s" % (len(sub), len(have), missing_fd))
w("Image XObjects=%d  Pages /Type/Page=%d" % (raw.count("/Subtype /Image") + raw.count("/Subtype/Image"),
                                              len(re.findall(r"/Type\s*/Page[^s]", raw))))

# ---------- 6. info dict ----------
for m in re.finditer(r"/(Title|Author|Subject|Creator|Producer|Keywords)\s*(\(|<)[^>]{0,120}?>", raw):
    w("INFO %s %s" % (m.group(1), m.group(0)[:120].replace("\n", " ")))

io.open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("written", len(lines))
