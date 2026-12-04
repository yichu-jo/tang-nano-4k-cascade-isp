import os
import shutil
import hashlib

REP = r"D:/qoderproject/qiansai/report"
REAL = os.path.join(REP, "技术文档_v1.docx")
TMP = os.path.join(REP, "_exp_src.docx")
OUT = r"D:/qoderproject/qiansai/dist/ab_swap_tmp.txt"


def md5sum(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


shutil.copyfile(REAL, TMP)
lines = ["A/B：临时件 _exp_src.docx 现在 = 未清元数据的原始 docx（跳过 python-docx 重写这一步）", ""]
for p in (REAL, TMP):
    lines.append("%s  字节=%d  md5=%s" % (p, os.path.getsize(p), md5sum(p)))
lines.append("")
lines.append("两份一致 = %s" % (md5sum(REAL) == md5sum(TMP)))
open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("ok")
