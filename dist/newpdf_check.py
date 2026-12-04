import io, re
from pdfminer.high_level import extract_pages

PDF = "D:/qoderproject/qiansai/\u6280\u672f\u6587\u6863_v1.pdf"
raw = io.open(PDF, "rb").read().decode("latin-1", "replace")
parts = []
for elems in extract_pages(PDF):
    buf = []
    for e in elems:
        g = getattr(e, "get_text", None)
        if callable(g):
            buf.append(g())
        if type(e).__name__ == "LTFigure":
            parts.append("FIG")
    parts.append("".join(buf))
txt = "".join(parts)
ns = re.sub(r"\s+", "", txt)
out = []
out.append("LTFigure \u4e2a\u6570=%d" % ns.count("FIG"))
out.append("/XObject /Image \u5f15\u7528=%d" % len(re.findall(r"/Subtype/Image", raw)))
for k in ("README \u7b2c 1 \u8282", "README \u7b2c 2 \u8282", "\u7b2c 1 \u8282", "\u7b2c 2 \u8282"):
    out.append("pdf(\u53bb\u7a7a\u767d) \u542b %r = %s" % (k, re.sub(r"\s+", "", k) in ns))
out.append("pdf \u539f\u59cb\u5b57\u8282\u91cc 'README' \u51fa\u73b0=%d" % raw.count("README"))
for k in ("963 \u5904", "106 kbps", "build 68", "\u6807\u5fd7\u683c", "\u65e0\u5904\u4e0d\u5bf9\u4e0a"):
    out.append("pdf(\u53bb\u7a7a\u767d) \u542b %r = %s" % (k, re.sub(r"\s+", "", k) in ns))
for bad in ("\u5927\u7a7a\u6863", "uart_log_20261031", "24 \u4efd\u65e5\u5fd7", "\u5b66\u6821", "\u5927\u5b66", "\u5b66\u9662",
            "\u5b9e\u9a8c\u5ba4", "\u6307\u5bfc\u6559\u5e08"):
    out.append("\u7981\u8bcd %r \u51fa\u73b0=%s" % (bad, re.sub(r"\s+", "", bad) in ns))
io.open("D:/qoderproject/qiansai/dist/newpdf_check.txt", "w", encoding="utf-8").write("\n".join(out) + "\n")
print("done")
