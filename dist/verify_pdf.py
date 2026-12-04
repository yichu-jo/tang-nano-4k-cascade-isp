import os, re, hashlib
from pdfminer.high_level import extract_text, extract_pages

PROJ = r"D:/qoderproject/qiansai"
NEW = os.path.join(PROJ, "report", "_exp_out.pdf")
OLD = os.path.join(PROJ, "report", "archive_24页_缺引脚表.pdf")   # 仅用于对照格式，不是基线
BASE = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")  # 补丁前的基线

out = []
checks = []


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def facts(tag, p):
    raw = open(p, "rb").read()
    pages = sum(1 for _ in extract_pages(p))
    txt = extract_text(p)
    nimg = len(re.findall(rb"/Subtype\s*/Image", raw))
    brand = "Word" if "Microsoft" in raw.decode("latin-1", "replace") else "?"
    return {"tag": tag, "path": p, "bytes": os.path.getsize(p), "md5": md5(p),
            "nlink": os.stat(p).st_nlink, "pages": pages, "nimg": nimg, "brand": brand,
            "txt": txt, "raw": raw}


if not os.path.isfile(NEW):
    out.append("新 PDF 还没生成：%s" % NEW)
else:
    new = facts("新导出 _exp_out.pdf", NEW)
    old = facts("补丁前基线（提交件那份）", BASE)
    out.append("=== 基本信息 ===")
    for f in (old, new):
        out.append("%s\n  路径=%s\n  字节=%d md5=%s 硬链接=%d\n  页数=%d 图像XObject=%d Producer含%s"
                   % (f["tag"], f["path"], f["bytes"], f["md5"], f["nlink"], f["pages"], f["nimg"], f["brand"]))
    out.append("")
    out.append("=== 判据 ===")
    checks.append(("页数与基线一致（25）", new["pages"] == old["pages"] == 25, "%d vs %d" % (new["pages"], old["pages"])))
    checks.append(("图像对象数与基线一致", new["nimg"] == old["nimg"], "%d vs %d" % (new["nimg"], old["nimg"])))
    checks.append(("新句已在正文", ("按没按过" in new["txt"]) and ("原始状态" in new["txt"]), ""))
    checks.append(("基线里没有新句（证明确实是新版）", "按没按过" not in old["txt"], ""))
    checks.append(("md5 与基线不同", new["md5"] != old["md5"], ""))
    banned = ["大学", "学院", "学校", "姓名", "学号", "指导老师", "平芜春烬"]
    for w in banned:
        checks.append(("正文无 %s" % w, w not in new["txt"], ""))
    rawnew = new["raw"].decode("latin-1", "replace")
    i = rawnew.find("Author")
    seg = rawnew[i:i + 60] if i != -1 else "(整个 PDF 明文里找不到 Author 键)"
    out.append("元数据 Author 片段：%s" % seg)
    checks.append(("元数据不再有账户昵称", "平芜春烬" not in rawnew, ""))
    out.append("")
    difftxt_new = [l for l in new["txt"].split("\n") if l.strip()]
    difftxt_old = [l for l in old["txt"].split("\n") if l.strip()]
    sm_new = set(difftxt_new)
    sm_old = set(difftxt_old)
    only_new = [l for l in difftxt_new if l not in sm_old]
    only_old = [l for l in difftxt_old if l not in sm_new]
    out.append("=== 逐行差异（新有旧无 / 旧有新无）===")
    out.append("新有旧无 %d 行：" % len(only_new))
    for l in only_new[:12]:
        out.append("  + %s" % l[:120])
    out.append("旧有新无 %d 行：" % len(only_old))
    for l in only_old[:12]:
        out.append("  - %s" % l[:120])
    checks.append(("差异只由新增那一条引起（旧有新无 <= 3 行）", len(only_old) <= 3, "%d 行" % len(only_old)))
    out.append("")
    out.append("=== 断言 ===")
    bad = 0
    for name, ok, note in checks:
        out.append("%s  %s  %s" % (("PASS" if ok else "FAIL"), name, note))
        if not ok:
            bad += 1
    out.append("")
    out.append("RESULT = %s" % ("ALL_PASS" if bad == 0 else ("FAIL %d 项" % bad)))

open(os.path.join(PROJ, "dist", "verify_pdf.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
print("ok")
