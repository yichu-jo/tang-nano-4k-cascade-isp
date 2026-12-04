import os, shutil, hashlib, re

PROJ = r"D:/qoderproject/qiansai"
REP = os.path.join(PROJ, "report")
NEW_PDF = os.path.join(REP, "_exp_out.pdf")
DOC_PDF = os.path.join(REP, "技术文档_v1.pdf")
NEW_DOCX = os.path.join(REP, "_exp_src.docx")
DOC_DOCX = os.path.join(REP, "技术文档_v1.docx")
SUB = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")
MANIFEST = os.path.join(PROJ, "提交件", "清单.txt")
VERIFY = os.path.join(PROJ, "dist", "verify_pdf.txt")
LOG = os.path.join(PROJ, "dist", "swap_pdf.txt")


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


lines = []


def note(m):
    lines.append(m)


gate = open(VERIFY, encoding="utf-8").read() if os.path.isfile(VERIFY) else ""
if "RESULT = ALL_PASS" not in gate:
    note("拒绝替换：dist/verify_pdf.txt 里没有 RESULT = ALL_PASS（先跑 verify_pdf.py）")
    open(LOG, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    raise SystemExit("gate failed")

note("门禁通过：verify_pdf.txt = ALL_PASS")
assert os.path.isfile(NEW_PDF), NEW_PDF

old_md5 = md5(DOC_PDF)
old_bytes = os.path.getsize(DOC_PDF)
note("替换前 基线 PDF：md5=%s 字节=%d" % (old_md5, old_bytes))

# 1) docx：用清空 author 的那份覆盖回真名，保证源件一致
shutil.copyfile(NEW_DOCX, DOC_DOCX)
note("docx 覆盖：%s（md5=%s，字节=%d）" % (DOC_DOCX, md5(DOC_DOCX), os.path.getsize(DOC_DOCX)))

# 2) 先删旧 PDF 再放新 PDF，避免 Word 式“写同名”把硬链接留在旧内容上
os.remove(DOC_PDF)
shutil.move(NEW_PDF, DOC_PDF)
note("新 PDF 就位：%s（md5=%s，字节=%d，硬链接=%d）"
     % (DOC_PDF, md5(DOC_PDF), os.path.getsize(DOC_PDF), os.stat(DOC_PDF).st_nlink))

# 3) 重建提交件里的硬链接
if os.path.exists(SUB):
    os.remove(SUB)
os.link(DOC_PDF, SUB)
same = md5(SUB) == md5(DOC_PDF) and os.path.getsize(SUB) == os.path.getsize(DOC_PDF)
note("提交件硬链接重建：%s 字节=%d md5=%s 硬链接=%d 内容一致=%s"
     % (SUB, os.path.getsize(SUB), md5(SUB), os.stat(SUB).st_nlink, same))
assert same and os.stat(SUB).st_nlink == 2

# 4) 清临时件
os.remove(NEW_DOCX)
note("临时件已清：%s 存在=%s" % (NEW_DOCX, os.path.exists(NEW_DOCX)))

# 5) 更新清单
txt = open(MANIFEST, encoding="utf-8").read()
new_md5 = md5(SUB)
new_bytes = os.path.getsize(SUB)
pat = re.compile(r"嵌赛技术文档-FPGA实时图像预处理加速系统\.pdf\s+[\d,]+ B\s+md5=" + old_md5)
if pat.search(txt):
    txt2 = pat.sub("嵌赛技术文档-FPGA实时图像预处理加速系统.pdf　　%s B　　md5=%s"
                   % ("{:,}".format(new_bytes), new_md5), txt, count=1)
    open(MANIFEST, "w", encoding="utf-8").write(txt2)
    note("清单已改写旧 md5=%s 那一行为新值" % old_md5)
else:
    note("清单里没匹配到旧行（旧 md5=%s），已追加更正说明" % old_md5)
    with open(MANIFEST, "a", encoding="utf-8") as fh:
        fh.write("\n—— 更正 2026-11-03 ——\n技术文档已于 §2.2.3（8）补一句后重导，现值：字节=%s md5=%s\n"
                 % ("{:,}".format(new_bytes), new_md5))

# 6) 附一段变更说明
with open(MANIFEST, "a", encoding="utf-8") as fh:
    fh.write("      2026-11-03 重导：§2.2.3（8）新增“标志字节是原始状态、不叠加分屏显示门控”一条；"
             "旧版 md5=%s（25 页不变，页数/图数已核）\n" % old_md5)
note("清单变更说明已追加")
open(LOG, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("SWAP_OK new_md5=" + new_md5)
