import os

PROJ = r"D:/qoderproject/qiansai"
p = os.path.join(PROJ, "report", "技术文档_v1.pdf")
txt = open(p, "rb").read().decode("latin-1", "replace")
lines = []
for key in ("Producer", "Creator", "CreationDate", "ModDate", "Title", "Author"):
    i = txt.find(key)
    while i != -1:
        seg = txt[i:i + 140].split("\n")[0]
        lines.append("%s -> %s" % (key, seg))
        i = txt.find(key, i + 1)
        if len(lines) > 40:
            break
lines.append("")
for brand in ("Microsoft", "WPS", "Kingsoft", "Aspose", "iText", "OpenPDF", "LibreOffice", "Word", "Python"):
    lines.append("含 %-12s : %s" % (brand, "是" if brand.lower() in txt.lower() else "否"))
open(os.path.join(PROJ, "dist", "pdf_info.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("ok")
