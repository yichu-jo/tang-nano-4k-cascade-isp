# -*- coding: utf-8 -*-
"""把两个未解码的 PDF 用 pdfminer 抽出正文再判归属；顺带清掉 D 盘内部那份同字节冗余包。"""
import os, re, hashlib, zipfile
from pdfminer.high_level import extract_text

DESK = "C:/Users/23151/Desktop"
KEY = re.compile(r"嵌赛|嵌入式芯片与系统设计|FPGA|Tang\s?Nano|OV5640|GW1N|图像预处理|HyperRAM|高云|59054|Sobel", re.I)
log = []
for n in ["bf4c15aa87eec58270e26a5970114822.pdf", "d863a974-2595-4db2-a43b-709e64cc392e.pdf",
          "34fbe7c958e2afdc611ca68f07104ce9.docx"]:
    p = os.path.join(DESK, n)
    try:
        if n.endswith(".docx"):
            with zipfile.ZipFile(p) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))
        else:
            t = extract_text(p)
    except Exception as e:
        t = "抽取失败 " + str(e)[:60]
    hits = sorted(set(KEY.findall(t)))
    log.append("%-46s 字数=%5d 命中项目词：%s" % (n, len(t), hits or "无"))
    log.append("    正文开头：%s" % re.sub(r"\s+", " ", t)[:200])
    log.append("")

a, b = "dist/code_b68.rar", "dist/code_b68_new.rar"
pa, pb = [os.path.join(DESK, x) for x in (a, b)]
pa, pb = [os.path.join("D:/qoderproject/qiansai", x.replace("/", os.sep)) for x in (a, b)]
if os.path.isfile(pb) and os.path.isfile(pa):
    same = hashlib.md5(open(pa, "rb").read()).hexdigest() == hashlib.md5(open(pb, "rb").read()).hexdigest()
    if same:
        os.remove(pb)
    log.append("dist/code_b68_new.rar 与 code_b68.rar 同内容=%s，已删冗余=%s" % (same, same))
open("dist/pdf_sniff.txt", "w", encoding="utf-8").write("\n".join(log))
print("ok")
