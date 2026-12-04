import os
import shutil
from docx import Document

REP = r"D:/qoderproject/qiansai/report"
SRC = os.path.join(REP, "技术文档_v1.docx")
DST = os.path.join(REP, "_ab_src.docx")
OUT = r"D:/qoderproject/qiansai/dist/ab_meta.txt"

shutil.copyfile(SRC, DST)
lines = ["A/B 准备：把未改元数据的 docx 复制成 ASCII 名 _ab_src.docx", ""]
for p in (SRC, DST):
    cp = Document(p).core_properties
    lines.append("%s" % p)
    lines.append("  字节=%d" % os.path.getsize(p))
    for k in ("author", "last_modified_by", "title", "subject", "keywords", "category", "comments", "revision"):
        lines.append("  %-17s = %r" % (k, getattr(cp, k)))
    lines.append("")
open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("ok")
