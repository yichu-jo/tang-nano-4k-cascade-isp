import os
import re
import json
import hashlib
from pdfminer.high_level import extract_pages

PROJ = "D:/qoderproject/qiansai"
NEW = PROJ + "/report/技术文档_v1(1).pdf"
BASE = PROJ + "/提交件/嵌赛技术文档-FPGA实时图像预处理加速系统.pdf"
OUT = PROJ + "/dist/verify_pdf.txt"

ADDED = "split、freeze两个比特是开关的原始状态，不叠加上面（7）说的5～9档显示门控：所以日志里会出现非邻域档位下split=1而屏上标志格仍是深灰。上报的是按没按过，屏上画的是这档有没有东西可看，两者口径不同但不是数据打架。"

FIGS = ["图2-1", "图2-2", "图2-3", "图2-4", "图2-5", "图3-1", "图3-2", "图3-3",
        "图3-4", "图3-5", "图3-6", "图3-7", "图3-8"]
BANNED = ["大学", "学院", "学校", "姓名", "学号", "指导老师"]

rows = []
lines = []


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def page_text(p):
    per = []
    for elems in extract_pages(p):
        buf = []
        for e in elems:
            get = getattr(e, "get_text", None)
            if callable(get):
                buf.append(get())
        per.append("".join(buf))
    return per


def font_audit(p):
    txt = open(p, "rb").read().decode("latin-1", "replace")
    blocks = {}
    for m in re.finditer(r"(\d+)\s+0\s+obj(.{0,900}?)endobj", txt, re.S):
        blocks[int(m.group(1))] = m.group(2)
    total = 0
    embedded = 0
    names = set()
    for m in re.finditer(r"/Type\s*/Font[^>]{0,400}?/Subtype\s*/([A-Za-z0-9]+)", txt):
        seg = txt[max(0, m.start() - 60):m.end() + 400]
        bm = re.search(r"/BaseFont\s*/([A-Za-z0-9+\-.]+)", seg)
        if bm:
            names.add(bm.group(1).split("+")[-1])
        if str(m.group(1)) in ("Type0",):
            continue
        total += 1
        has = bool(re.search(r"FontFile2|FontFile3|/FontFile[^23]", seg))
        if not has:
            dm = re.search(r"FontDescriptor\s+(\d+)\s+0\s+R", seg)
            if dm:
                sub = blocks.get(int(dm.group(1)), "")
                has = bool(re.search(r"FontFile2|FontFile3|/FontFile[^23]", sub))
        embedded += 1 if has else 0
    return {"leaf_fonts": total, "embedded": embedded, "families": sorted(names)}


def image_audit(p):
    txt = open(p, "rb").read().decode("latin-1", "replace")
    n = len(re.findall(r"/Subtype\s*/Image", txt))
    smask = len(re.findall(r"/SMask\s+\d+\s+0\s+R", txt))
    return {"img_objects": n, "smask_refs": smask}


def info_dict(p):
    txt = open(p, "rb").read().decode("latin-1", "replace")
    vals = {}
    for key in ("Title", "Author", "Subject", "Creator", "Producer"):
        m = re.search(r"/" + key + r"\s*(\((?:[^)\\]|\\.)*\)|<([0-9A-Fa-f]+)>)", txt)
        raw = ""
        if m:
            raw = m.group(1) or ""
            if not raw and m.group(2):
                raw = bytes.fromhex(m.group(2)).decode("latin-1")
        if raw.startswith("("):
            raw = raw[1:-1]
        if raw.startswith("\xfe\xff"):
            raw = raw[2:]
        raw = raw.replace("\x00", "")
        vals[key] = raw.strip()
    return vals


res = {}
for tag, path in [("OLD", BASE), ("NEW", NEW)]:
    per = page_text(path)
    res[tag] = {
        "path": path,
        "bytes": os.path.getsize(path),
        "md5": md5(path),
        "pages": len(per),
        "cjk": sum(len(re.findall(r"[\u4e00-\u9fff]", t)) for t in per),
        "norm": re.sub(r"\s+", "", "".join(per)),
        "fonts": font_audit(path),
        "images": image_audit(path),
        "info": info_dict(path),
    }

o, n = res["OLD"], res["NEW"]
lines.append("=== 文件级 ===")
for tag, f in (("旧（提交件基线）", o), ("新（本次导出）", n)):
    lines.append("%s: 字节=%d 页=%d 汉字=%d md5=%s" % (tag, f["bytes"], f["pages"], f["cjk"], f["md5"]))
    lines.append("   字体: 叶子=%d 内嵌=%d 族=%s" % (f["fonts"]["leaf_fonts"], f["fonts"]["embedded"], ",".join(f["fonts"]["families"])))
    lines.append("   图像: XObject=%d 其中SMask引用=%d" % (f["images"]["img_objects"], f["images"]["smask_refs"]))
    lines.append("   元数据: " + " | ".join("%s=%s" % (k, v or "(空)") for k, v in f["info"].items()))

mid_old = mid_new = ""
common = 0
lim = min(len(o["norm"]), len(n["norm"]))
while common < lim and o["norm"][common] == n["norm"][common]:
    common += 1
tail = 0
while tail < (lim - common) and o["norm"][len(o["norm"]) - 1 - tail] == n["norm"][len(n["norm"]) - 1 - tail]:
    tail += 1
mid_old = o["norm"][common:len(o["norm"]) - tail]
mid_new = n["norm"][common:len(n["norm"]) - tail]
lines.append("")
lines.append("=== 正文差异（去空白后取公共前后缀）===")
lines.append("公共前缀 %d 字 / 公共后缀 %d 字" % (common, tail))
lines.append("旧版独有 %d 字: %s" % (len(mid_old), mid_old[:200] or "(空)"))
lines.append("新版独有 %d 字: %s" % (len(mid_new), mid_new[:200] or "(空)"))

figs_ok = [k for k in FIGS if k in n["norm"]]
lines.append("")
lines.append("=== 图号 ===")
lines.append("新版 13 图号齐备: %d/13  缺: %s" % (len(figs_ok), ",".join([k for k in FIGS if k not in figs_ok]) or "无"))

checks = [
    ("新版页数=25", n["pages"] == 25, n["pages"]),
    ("页数与基线一致", n["pages"] == o["pages"], "%d/%d" % (n["pages"], o["pages"])),
    ("旧版正文无丢段（旧独有=0字）", len(mid_old) == 0, len(mid_old)),
    ("新独只有新增那一条", mid_new.replace("（", "").replace("）", "") and len(mid_new) <= 140, len(mid_new)),
    ("新增句逐字命中", ADDED in n["norm"], ""),
    ("基线不含新增句", ADDED not in o["norm"], ""),
    ("md5与基线不同", n["md5"] != o["md5"], ""),
    ("新版字体全部内嵌", n["fonts"]["leaf_fonts"] == n["fonts"]["embedded"] and n["fonts"]["embedded"] > 0,
     "%d/%d" % (n["fonts"]["embedded"], n["fonts"]["leaf_fonts"])),
    ("新旧字体族一致", n["fonts"]["families"] == o["fonts"]["families"],
     "new=%s old=%s" % (",".join(n["fonts"]["families"]), ",".join(o["fonts"]["families"]))),
    ("图号13个齐备", len(figs_ok) == 13, len(figs_ok)),
    ("图像对象不少于13", n["images"]["img_objects"] >= 13, n["images"]["img_objects"]),
    ("字节数小于50MB", n["bytes"] < 50 * 1024 * 1024, n["bytes"]),
]
for w in BANNED:
    checks.append(("正文无" + w, w not in n["norm"], ""))
checks.append(("元数据昵称与基线一致（未新增身份）",
               n["info"]["Author"] == o["info"]["Author"],
               "new=%s old=%s" % (n["info"]["Author"] or "(空)", o["info"]["Author"] or "(空)")))

lines.append("")
lines.append("=== 断言 ===")
bad = 0
for name, ok, note in checks:
    lines.append("%s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
    bad += 0 if ok else 1
lines.append("")
lines.append("RESULT = " + ("ALL_PASS" if bad == 0 else "FAIL %d 项" % bad))

open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
open(PROJ + "/dist/verify_pdf.json", "w", encoding="utf-8").write(
    json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "norm"} for k, v in res.items()},
               ensure_ascii=False, indent=1))
print("done")
