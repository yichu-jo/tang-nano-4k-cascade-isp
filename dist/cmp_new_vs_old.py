import os
import re
import hashlib
from pdfminer.high_level import extract_pages
from pdfminer.high_level import extract_text

PROJ = r"D:/qoderproject/qiansai"
NEWF = os.path.join(PROJ, "report", "技术文档_v1(1).pdf")
OLDF = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")
HAN = re.compile(r"[一-鿿]")


def md5sum(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def basics(p):
    raw = open(p, "rb").read()
    n = sum(1 for _ in extract_pages(p))
    return {"bytes": os.path.getsize(p), "md5": md5sum(p), "pages": n,
            "nimg": len(re.findall(rb"/Subtype\s*/Image", raw)),
            "text": extract_text(p), "nick": "平芜春烬" in raw.decode("latin-1", "replace")}


lines = []
if not os.path.isfile(NEWF):
    lines.append("找不到新导出的文件：%s" % NEWF)
else:
    a = basics(OLDF)
    b = basics(NEWF)
    lines.append("=== 文件级 ===")
    lines.append("%-10s %-14s %-12s %-8s %-8s %-10s" % ("", "字节", "页数", "图像", "汉字", "含昵称"))
    for tag, d in (("提交件旧版", a), ("新导出", b)):
        lines.append("%-10s %-14d %-12d %-8d %-8d %-10s" % (tag, d["bytes"], d["pages"], d["nimg"],
                                                             len(HAN.findall(d["text"])), "是" if d["nick"] else "否"))
    lines.append("md5 旧 = %s" % a["md5"])
    lines.append("md5 新 = %s" % b["md5"])
    lines.append("md5 相同吗：%s" % ("相同（那根本没变）" if a["md5"] == b["md5"] else "不同"))
    lines.append("")

    la = [x.strip() for x in a["text"].split("\n") if x.strip()]
    lb = [x.strip() for x in b["text"].split("\n") if x.strip()]
    sa, sb = set(la), set(lb)
    only_b = [x for x in lb if x not in sa]
    only_a = [x for x in la if x not in sb]
    lines.append("=== 文本行差异（按整行比对）===")
    lines.append("新版独有 %d 行；旧版独有 %d 行" % (len(only_b), len(only_a)))
    lines.append("")
    lines.append("新版独有（这就是新增内容）：")
    for x in only_b[:25]:
        lines.append("  + " + x)
    lines.append("")
    lines.append("旧版独有（如果非空，说明有内容丢了或换行了）：")
    for x in only_a[:25]:
        lines.append("  - " + x)
    lines.append("")

    lines.append("=== 关键句检查（新版）===")
    for key in ("按没按过", "原始状态", "5～9 档显示门控", "深灰"):
        lines.append("  含 %-12s : %s" % (key, "是" if key in b["text"] else "否"))
    lines.append("=== 匿名与合规（新版）===")
    for w in ("大学", "学院", "学校", "姓名", "学号", "指导老师"):
        lines.append("  正文含 %-6s : %d 次" % (w, b["text"].count(w)))
    lines.append("  元数据含账户昵称 : %s" % ("是" if b["nick"] else "否"))
    lines.append("")
    lines.append("=== 图号与表号出现次数（旧 vs 新）===")
    for pat in (r"图 [23]-\d", r"表 \d-\d"):
        ca = {}
        cb = {}
        for m in re.findall(pat, a["text"]):
            ca[m] = ca.get(m, 0) + 1
        for m in re.findall(pat, b["text"]):
            cb[m] = cb.get(m, 0) + 1
        keys = sorted(set(list(ca.keys()) + list(cb.keys())))
        lines.append("  %s: %s" % (pat, "  ".join("%s %d/%d" % (k, ca.get(k, 0), cb.get(k, 0)) for k in keys)))

open(os.path.join(PROJ, "dist", "cmp_new_vs_old.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("done")
