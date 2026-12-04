import os
import re
import json
import difflib
import hashlib
from pdfminer.high_level import extract_pages

PROJ = "D:/qoderproject/qiansai"
NEW = PROJ + "/report/技术文档_v1(1).pdf"
BASE = PROJ + "/提交件/嵌赛技术文档-FPGA实时图像预处理加速系统.pdf"
TXT = PROJ + "/dist/verify_pdf.txt"

ADDED_KEY = ["原始状态", "5～9档显示门控", "按没按过", "不是数据打架"]
FIGS = ["图2-1", "图2-2", "图2-3", "图2-4", "图2-5", "图3-1", "图3-2", "图3-3",
        "图3-4", "图3-5", "图3-6", "图3-7", "图3-8"]
BANNED = ["大学", "学院", "学校", "姓名", "学号", "指导老师"]
FONT_KEYS = ("FontFile2", "FontFile3", "FontFile")

lines = []


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_text(p):
    per = []
    for elems in extract_pages(p):
        buf = []
        for e in elems:
            get = getattr(e, "get_text", None)
            if callable(get):
                buf.append(get())
        per.append(re.sub(r"\s+", "", "".join(buf)))
    return per


def font_table(p):
    txt = open(p, "rb").read().decode("latin-1", "replace")
    blocks = {}
    for m in re.finditer(r"(\d+)\s+0\s+obj(.{0,700}?)endobj", txt, re.S):
        blocks[int(m.group(1))] = m.group(2)

    def has_file(body, depth):
        for k in FONT_KEYS:
            if "/" + k in body:
                return True
        if depth > 3:
            return False
        dm = re.search(r"FontDescriptor\s+(\d+)\s+0\s+R", body)
        if dm and has_file(blocks.get(int(dm.group(1)), ""), depth + 1):
            return True
        for om in re.finditer(r"DescendantFonts\s*\[\s*(\d+)\s+0\s+R", body):
            if has_file(blocks.get(int(om.group(1)), ""), depth + 1):
                return True
        return False

    leaves = []
    for num, body in sorted(blocks.items()):
        if "/Type" not in body or "/Font" not in body:
            continue
        m = re.search(r"/Type\s*/Font\b", body)
        if not m:
            continue
        sm = re.search(r"/Subtype\s*/([A-Za-z0-9]+)", body)
        st = sm.group(1) if sm else "?"
        if st in ("FontDescriptor",):
            continue
        bm = re.search(r"/BaseFont\s*/([A-Za-z0-9+\-.]+)", body)
        leaves.append({"obj": num, "subtype": st,
                       "base": bm.group(1) if bm else "?",
                       "embedded": has_file(body, 0)})
    return leaves


def images(p):
    txt = open(p, "rb").read().decode("latin-1", "replace")
    return len(re.findall(r"/Subtype\s*/Image", txt)), len(re.findall(r"/SMask\s+\d+\s+0\s+R", txt))


def info(p):
    txt = open(p, "rb").read().decode("latin-1", "replace")
    out = {}
    for key in ("Title", "Author", "Subject", "Creator", "Producer"):
        m = re.search(r"/" + key + r"\s*(\((?:[^)\\]|\\.)*\))", txt)
        raw = m.group(1)[1:-1] if m else ""
        if "feff" in raw.lower() or raw.startswith("\xfe\xff"):
            raw = raw[2:]
        out[key] = raw.replace("\x00", "").strip()
    return out


def summarize(path, tag):
    pages = norm_text(path)
    joined = "".join(pages)
    ft = font_table(path)
    nimg, nsmask = images(path)
    fam = sorted({re.sub(r"^[A-Z]{6}\+", "", f["base"]) for f in ft if f["base"] != "?"})
    lines.append("%s: 字节=%d 页=%d 汉字=%d md5=%s" % (
        tag, os.path.getsize(path), len(pages),
        sum(len(re.findall(r"[\u4e00-\u9fff]", t)) for t in pages), md5(path)))
    lines.append("   字体对象=%d 全部内嵌=%s 族=%s" % (len(ft), all(f["embedded"] for f in ft), ",".join(fam)))
    for f in ft:
        lines.append("      obj%-4d %-14s %-26s %s" % (f["obj"], f["subtype"], f["base"], "内嵌" if f["embedded"] else "未内嵌"))
    lines.append("   图像XObject=%d (SMask引用%d) 可视图=%d" % (nimg, nsmask, nimg - nsmask))
    lines.append("   元数据=" + " | ".join("%s:%s" % (k, v or "空") for k, v in info(path).items()))
    return {"pages": pages, "joined": joined, "fonts": ft, "nimg": nimg, "nsmask": nsmask}


lines.append("=== 文件级 ===")
o = summarize(BASE, "旧（提交件基线）")
n = summarize(NEW, "新（本次 WPS 导出）")

lines.append("")
lines.append("=== 归一化正文 difflib 逐字比对 ===")
sm = difflib.SequenceMatcher(None, o["joined"], n["joined"], autojunk=False)
ops = [op for op in sm.get_opcodes() if op[0] != "equal"]
ins = dele = rep = 0
for tag, i1, i2, j1, j2 in ops:
    if tag == "insert":
        ins += j2 - j1
    elif tag == "delete":
        dele += i2 - i1
    else:
        rep += 1
    lines.append("  %-8s 旧[%d:%d]=%r 新[%d:%d]=%r" % (tag, i1, i2, o["joined"][i1:i2][:90], j1, j2, n["joined"][j1:j2][:90]))
lines.append("  合计 新增%d字 删除%d字 replace块%d处" % (ins, dele, rep))

figs_ok = [k for k in FIGS if k in n["joined"]]
lines.append("")
lines.append("图号命中 %d/13，缺：%s" % (len(figs_ok), ",".join([k for k in FIGS if k not in figs_ok]) or "无"))

checks = [
    ("新版页数=25", len(n["pages"]) == 25, len(n["pages"])),
    ("页数与基线一致", len(n["pages"]) == len(o["pages"]), ""),
    ("归一化正文零删除", dele == 0, dele),
    ("正文只新增（无replace改写块）", rep == 0, rep),
    ("新增字数=83", ins == 83, ins),
    ("新增句关键短语齐备", all(k in n["joined"] for k in ADDED_KEY), ""),
    ("基线不含新增句", not all(k in o["joined"] for k in ADDED_KEY), ""),
    ("新版字体对象全部内嵌", n["fonts"] and all(f["embedded"] for f in n["fonts"]), "%d个" % len(n["fonts"])),
    ("字体族与基线一致",
     sorted({re.sub(r"^[A-Z]{6}\+", "", f["base"]) for f in n["fonts"] if f["base"] != "?"})
     == sorted({re.sub(r"^[A-Z]{6}\+", "", f["base"]) for f in o["fonts"] if f["base"] != "?"}), ""),
    ("13个图号齐备", len(figs_ok) == 13, len(figs_ok)),
    ("可视图像对象>=13", (n["nimg"] - n["nsmask"]) >= 13, n["nimg"] - n["nsmask"]),
    ("字节数<50MB", os.path.getsize(NEW) < 50 * 1024 * 1024, os.path.getsize(NEW)),
    ("md5与基线不同", md5(NEW) != md5(BASE), ""),
]
for w in BANNED:
    checks.append(("正文无" + w, w not in n["joined"], ""))

lines.append("")
lines.append("=== 断言 ===")
bad = 0
for name, ok, note in checks:
    lines.append("%s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
    bad += 0 if ok else 1
lines.append("")
lines.append("RESULT = " + ("ALL_PASS" if bad == 0 else "FAIL %d 项" % bad))

open(TXT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("done")
