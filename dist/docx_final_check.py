import io, re, zipfile, os
import html as H

P = "D:/qoderproject/qiansai/report/\u6280\u672f\u6587\u6863_v1.docx"
x = zipfile.ZipFile(P).read("word/document.xml").decode("utf-8")
txt = H.unescape("".join(re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", x, re.S)))
out = []
out.append("docx size=%d mtime=%s" % (os.path.getsize(P), os.path.getmtime(P)))
out.append("README \u7b2c 1 \u8282 \u51fa\u73b0=%d ; README \u7b2c 2 \u8282 \u51fa\u73b0=%d"
           % (txt.count("README \u7b2c 1 \u8282"), txt.count("README \u7b2c 2 \u8282")))
out.append("\u6bb5\u843d=%d \u8868\u683c=%d \u56fe=%d"
           % (x.count("<w:p "), x.count("<w:tbl>"), x.count("<w:drawing>")))
for m in ("963 \u5904", "21 \u5b57\u8282", "bb2e", "\u20092.2.3"):
    out.append("marker %r = %s" % (m, m in txt))
io.open("D:/qoderproject/qiansai/dist/docx_final_check.txt", "w", encoding="utf-8").write("\n".join(out) + "\n")
print("done")
