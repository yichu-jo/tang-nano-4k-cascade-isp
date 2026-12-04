# -*- coding: utf-8 -*-
"""补完 consolidate_stage 里没跑到的几步：归属核查、archive_c 说明、旧版文档存档、提交件清单。"""
import os, shutil, hashlib

PROJ = "D:/qoderproject/qiansai"
DESK = "C:/Users/23151/Desktop"
OUT = os.path.join(PROJ, "提交件")
WPS = "C:/Users/23151/Documents/WPS Cloud Files/.1170800407/cachedata"
log = []


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


d_index = {}
for dp, dns, fns in os.walk(PROJ):
    dns[:] = [d for d in dns if d not in {"__pycache__", ".git"}]
    for fn in fns:
        p = os.path.join(dp, fn)
        try:
            d_index.setdefault(os.path.getsize(p), []).append(p)
        except OSError:
            pass

log.append("=== 归属核查：Desktop 上哈希命名的文件 ===")
for n in ["34fbe7c958e2afdc611ca68f07104ce9.docx", "bf4c15aa87eec58270e26a5970114822.pdf",
          "d863a974-2595-4db2-a43b-709e64cc392e.pdf", "实验视频.zip", "~$赛题.docx"]:
    p = os.path.join(DESK, n)
    if not os.path.isfile(p):
        log.append("  %-46s 不存在" % n)
        continue
    s = os.path.getsize(p)
    hits = [q for q in d_index.get(s, []) if md5(q) == md5(p)]
    head = ""
    try:
        with open(p, "rb") as f:
            head = f.read(200)
    except OSError:
        pass
    log.append("  %-46s %10d B  D盘同内容：%s  头：%s" % (n, s, "; ".join(hits) or "无", head[:24]))

log.append("")
log.append("=== archive_c 说明 ===")
DST = os.path.join(PROJ, "archive_c", "tangnano4k_image_preproc")
files = sorted(os.path.relpath(os.path.join(dp, f), DST).replace("\\", "/")
               for dp, _, fs in os.walk(DST) for f in fs)
with open(os.path.join(PROJ, "archive_c", "README.md"), "w", encoding="utf-8") as f:
    f.write("# archive_c —— 从 C 盘收回的旧材料\n\n"
            "**不属于提交件，也不进代码包**，只作留档。\n\n"
            "## tangnano4k_image_preproc/\n"
            "另一套早期脚手架，原在 `C:\\Users\\23151\\Documents\\deepseek-harness\\default-workspace\\`，2026-10-31 收回。\n"
            "含 23 个 `src/*.v`、2 个 testbench、一份 Gowin 工程与一次 place&route 的产物。\n"
            "**未进提交包、未实机验证**；现役设计在 `prj/m3_live/`，以那份为准。\n\n"
            "文件清单（%d 个）：\n\n" % len(files) + "\n".join("- `%s`" % x for x in files) + "\n")
log.append("  %d 个文件，README 已写" % len(files))

log.append("")
log.append("=== 旧版技术文档存档 ===")
ARCH = os.path.join(PROJ, "report", "archive_versions")
os.makedirs(ARCH, exist_ok=True)
want = {"嵌赛技术文档-基于国产SoC FPGA的实时图像预处理与自诊断系统.pdf": "旧作品名版_改名前",
        "技术文档_v1.pdf": "早期版_1.03MB"}
for dp, _, fns in os.walk(WPS):
    for fn in fns:
        if fn in want:
            src = os.path.join(dp, fn)
            s = os.path.getsize(src)
            dup = [q for q in d_index.get(s, []) if md5(q) == md5(src)]
            dup = [q for q in dup if ARCH not in q]
            if dup:
                log.append("  跳过（D 盘已有同内容）：%s -> %s" % (fn, dup[0]))
                continue
            dst = os.path.join(ARCH, "%s__%s" % (want[fn], fn))
            if not os.path.isfile(dst):
                shutil.copy2(src, dst)
            log.append("  复制 %s (%d B) -> %s" % (fn, s, os.path.relpath(dst, PROJ).replace("\\", "/")))

log.append("")
log.append("=== 提交件/ 现状与清单 ===")
FIELD = {
    "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf": "报名表单·技术文档（PDF ≤50M）",
    "嵌赛代码-FPGA实时图像预处理加速系统.rar": "报名表单·全部代码（RAR ≤200M）",
    "嵌赛演示视频-FPGA实时图像预处理加速系统.mp4": "报名表单·演示视频（MP4/AVC ≤3 分钟 ≤300M）",
    "嵌赛作品海报-FPGA实时图像预处理加速系统.pdf": "报名表单·作品海报（PDF 或 PPT ≤50M）",
    "嵌赛作品海报-A3后备版.pdf": "海报 A3 后备版（Word 打不开 A1 时改用）",
    "嵌赛作品海报-FPGA实时图像预处理加速系统.jpg": "海报预览图（不提交）",
    "59054-参赛作品承诺及使用授权书.pdf": "报名表单·承诺及使用授权书（PDF ≤50M）",
    "59054-参赛作品承诺及使用授权书.jpg": "承诺书扫描原件（留档，不提交）",
}
rows = []
for dp, _, fns in os.walk(OUT):
    for fn in sorted(fns):
        if fn == "清单.txt":
            continue
        p = os.path.join(dp, fn)
        rel = os.path.relpath(p, PROJ).replace("\\", "/")
        st = os.stat(p)
        nlink = getattr(st, "st_nlink", 1)
        rows.append((rel, fn, os.path.getsize(p), md5(p), nlink))
with open(os.path.join(OUT, "清单.txt"), "w", encoding="utf-8") as f:
    f.write("嵌赛 59054《FPGA实时图像预处理加速系统》提交件清单　2026-10-31 生成\n\n"
            "本目录除标注\"C 盘移入\"者外都是**硬链接**：数据只有一份，删这里不删仓库，反之亦然。\n"
            "**上传前现算 md5 与下面比对**（改 README 会重出代码包，链接可能指向旧内容）：\n"
            "    certutil -hashfile \"D:\\qoderproject\\qiansai\\提交件\\文件名\" MD5\n\n")
    for rel, fn, s, m, n in sorted(rows):
        f.write("%-58s %12d B  md5=%s  链接数=%d\n      %s\n\n"
                % (rel, s, m, n, FIELD.get(fn, "报名表单·开发板重要角度高清照片（最多4张）" if "开发板照片" in fn
                                            else "报名表单·作品全貌图（最多1张）")))
log.append("  %d 个文件" % len(rows))
for rel, fn, s, m, n in sorted(rows):
    log.append("    %-56s %10d B nlink=%d" % (rel, s, n))

log.append("")
log.append("=== Desktop 现状（项目相关是否已清空）===")
import re
KEY = re.compile(r"嵌赛|59054|海报|技术文档|承诺|授权|草稿|转码|报名", re.I)
left = [n for n in os.listdir(DESK) if KEY.search(n)]
log.append("  命中项目关键词的残留：%s" % (left or "无"))
sub = os.path.join(DESK, "报名照片")
log.append("  报名照片目录还在吗：%s" % os.path.isdir(sub))
open("dist/consolidate_finish.txt", "w", encoding="utf-8").write("\n".join(log))
print("done")
