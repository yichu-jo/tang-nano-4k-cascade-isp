import os
from docx import Document

HERE = r"D:/qoderproject/qiansai/report"
SRC = os.path.join(HERE, "技术文档_v1.docx")
TMP = os.path.join(HERE, "_exp_src.docx")

doc = Document(SRC)
cp = doc.core_properties
FIELDS = ("author", "last_modified_by", "title", "subject", "keywords", "category", "comments")
before = {k: getattr(cp, k) for k in FIELDS}
cp.author = ""
cp.last_modified_by = ""
doc.save(TMP)

doc2 = Document(TMP)
after = {k: getattr(doc2.core_properties, k) for k in FIELDS}
lines = ["docx 核心属性（导出前）："]
for k in FIELDS:
    lines.append("  %-18s = %r" % (k, before[k]))
lines.append("")
lines.append("清空 author / last_modified_by 后，写入临时件并回读校验：")
for k in FIELDS:
    lines.append("  %-18s = %r" % (k, after[k]))
lines.append("")
lines.append("临时件=%s 字节=%d" % (TMP, os.path.getsize(TMP)))
lines.append("回读校验：author=%s last_modified_by=%s" % ("空" if not after["author"] else "非空!", "空" if not after["last_modified_by"] else "非空!"))
open(os.path.join(HERE, "..", "dist", "docx_meta.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("ok")
