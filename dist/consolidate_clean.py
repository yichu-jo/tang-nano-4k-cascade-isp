# -*- coding: utf-8 -*-
"""删除 Desktop 上的项目重复件。每个文件删前现算 md5，与 D 盘原件一致才删，否则保留并报告。
另外顺带嗅一下 Desktop 上哈希命名文件的内容，确认它们不属于本项目（只读，不删）。"""
import os, zipfile, hashlib, re

DESK = "C:/Users/23151/Desktop"
PROJ = "D:/qoderproject/qiansai"


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


PAIRS = [
    ("嵌赛技术文档-FPGA实时图像预处理加速系统.pdf", "report/技术文档_v1.pdf"),
    ("嵌赛代码-FPGA实时图像预处理加速系统.rar", "dist/code_b68.rar"),
    ("嵌赛演示视频-FPGA实时图像预处理加速系统.mp4", "video/out/演示视频_草稿v5.mp4"),
    ("嵌赛演示视频-草稿v6-全画幅.mp4", "video/out/演示视频_草稿v6.mp4"),
    ("嵌赛作品海报-FPGA实时图像预处理加速系统.pdf", "report/poster/作品海报_FPGA实时图像预处理加速系统.pdf"),
    ("嵌赛作品海报-FPGA实时图像预处理加速系统.jpg", "report/poster/作品海报_FPGA实时图像预处理加速系统.jpg"),
    ("嵌赛作品海报-A3后备版.pdf", "report/poster/作品海报_A3后备版.pdf"),
    ("原片转码_1080p_非提交稿.mp4", "video/out/原片8K转码_1080p.mp4"),
    (os.path.join("报名照片", "作品全貌图.jpg"), "report/figs/fig2_3_overall.jpg"),
    (os.path.join("报名照片", "开发板照片1-正面带摄像头.jpg"), "report/figs/fig3_1_camera.jpg"),
    (os.path.join("报名照片", "开发板照片2-背面标签.jpg"), "report/figs/fig3_2_back.jpg"),
    (os.path.join("报名照片", "开发板照片3-裸板排针面.jpg"), "report/work/143.jpg"),
    (os.path.join("报名照片", "开发板照片4-裸板底面.jpg"), "report/work/144.jpg"),
]

log = ["=== 删除 Desktop 重复件（删前逐个比 md5）==="]
ok = fail = 0
for rel, twin in PAIRS:
    p = os.path.join(DESK, rel)
    q = os.path.join(PROJ, twin.replace("/", os.sep))
    if not os.path.isfile(p):
        log.append("  已不在：%s" % rel)
        continue
    if not os.path.isfile(q):
        log.append("  保留（D 盘原件不见了！）：%s" % rel)
        fail += 1
        continue
    a, b = md5(p), md5(q)
    if a != b:
        log.append("  保留（md5 不符 C=%s D=%s）：%s" % (a[:10], b[:10], rel))
        fail += 1
        continue
    os.remove(p)
    ok += 1
    log.append("  删 %s（%d B，md5=%s 与 %s 一致）" % (rel, os.path.getsize(q) if False else 0, a[:10], twin))
sub = os.path.join(DESK, "报名照片")
if os.path.isdir(sub) and not os.listdir(sub):
    os.rmdir(sub)
    log.append("  删空目录 报名照片/")
log.append("删除 %d 个，保留 %d 个" % (ok, fail))

log.append("")
log.append("=== 哈希命名文件内容嗅探（只读，不删）===")
KEY = re.compile(r"嵌赛|嵌入式|FPGA|Tang\s?Nano|OV5640|GW1N|图像预处理|HyperRAM|高云|59054", re.I)
for n in ["34fbe7c958e2afdc611ca68f07104ce9.docx", "bf4c15aa87eec58270e26a5970114822.pdf",
          "d863a974-2595-4db2-a43b-709e64cc392e.pdf", "实验视频.zip"]:
    p = os.path.join(DESK, n)
    txt = ""
    try:
        if n.endswith(".docx"):
            with zipfile.ZipFile(p) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            txt = re.sub(r"<[^>]+>", "", xml)[:4000]
        elif n.endswith(".pdf"):
            raw = open(p, "rb").read()
            txt = " ".join(re.findall(rb"[ -~]{8,}", raw)[:400].__str__().split())[:4000]
        elif n.endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                txt = " | ".join(z.namelist()[:40])
    except Exception as e:
        txt = "读取失败 " + str(e)[:80]
    hits = sorted(set(KEY.findall(txt)))
    log.append("  %-46s 命中项目词：%s" % (n, hits or "无"))
    log.append("      开头：%s" % txt[:180].replace("\n", " "))

log.append("")
log.append("=== Desktop 最终状态 ===")
import re as _re
K = _re.compile(r"嵌赛|59054|海报|技术文档|承诺|授权|草稿|转码|报名", re.I)
log.append("  命中项目关键词：%s" % ([n for n in os.listdir(DESK) if K.search(n)] or "无"))
open("dist/consolidate_clean.txt", "w", encoding="utf-8").write("\n".join(log))
print("deleted", ok, "kept", fail)
