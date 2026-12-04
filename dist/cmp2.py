import os
import re
import hashlib
from pdfminer.high_level import extract_pages
from pdfminer.high_level import extract_text
from pdfminer.layout import LTImage

PROJ = r"D:/qoderproject/qiansai"
NEWF = os.path.join(PROJ, "report", "技术文档_v1(1).pdf")
OLDF = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")
WS = re.compile(r"\s+")
HAN = re.compile(r"[一-鿿]")


def norm(s):
    return WS.sub("", s)


def per_page(p):
    """逐页：文本、图对象数、汉字数"""
    res = []
    for page in extract_pages(p):
        txt = []
        nimg = 0
        for obj in page:
            if isinstance(obj, LTImage):
                nimg += 1
            get = getattr(obj, "get_text", None)
            if callable(get):
                txt.append(get())
        s = "".join(txt)
        res.append({"text": s, "img": nimg, "han": len(HAN.findall(s))})
    return res


def meta(path):
    raw = open(path, "rb").read()
    out = {}
    txt = raw.decode("latin-1", "replace")
    for key in ("Title", "Author", "Subject", "Creator", "Producer", "CreationDate"):
        i = txt.find(key)
        val = "(无)"
        while i != -1:
            j = txt.find("(", i)
            if j == -1 or j - i > 16:
                i = txt.find(key, i + 1)
                continue
            k = txt.find(")", j)
            body = raw[j + 1:k]
            if body[:2] == b"\xfe\xff":
                val = body[2:].decode("utf-16-be", "replace")
            else:
                val = body.decode("latin-1", "replace")
            break
        out[key] = val
    return out


lines = []
a = per_page(OLDF)
b = per_page(NEWF)
lines.append("=== 页数与逐页 ===")
lines.append("旧 %d 页，新 %d 页" % (len(a), len(b)))
lines.append("")
lines.append("页  汉字旧->新        图对象旧->新     首行（新版）")
for i in range(max(len(a), len(b))):
    x = a[i] if i < len(a) else {"han": 0, "img": 0, "text": ""}
    y = b[i] if i < len(b) else {"han": 0, "img": 0, "text": ""}
    dh = y["han"] - x["han"]
    di = y["img"] - x["img"]
    mark = ""
    if dh:
        mark += "  汉字%+d" % dh
    if di:
        mark += "  图%+d" % di
    head = norm(y["text"])[:26]
    lines.append("p%-3d %-6d->%-6d %-6d->%-6d %s %s" % (i + 1, x["han"], y["han"], x["img"], y["img"], mark, head))
lines.append("")
lines.append("汉字合计 旧 %d / 新 %d / 差 %+d" % (sum(p["han"] for p in a), sum(p["han"] for p in b),
                                                 sum(p["han"] for p in b) - sum(p["han"] for p in a)))
lines.append("图对象合计 旧 %d / 新 %d" % (sum(p["img"] for p in a), sum(p["img"] for p in b)))

lines.append("")
lines.append("=== 归一化正文差异（去掉所有空白后取公共前后缀）===")
ta = norm("".join(p["text"] for p in a))
tb = norm("".join(p["text"] for p in b))
lo = 0
while lo < min(len(ta), len(tb)) and ta[lo] == tb[lo]:
    lo += 1
ro = 0
while ro < min(len(ta), len(tb)) - lo and ta[len(ta) - 1 - ro] == tb[len(tb) - 1 - ro]:
    ro += 1
mid_a = ta[lo:len(ta) - ro]
mid_b = tb[lo:len(tb) - ro]
lines.append("公共前缀 %d 字，公共后缀 %d 字" % (lo, ro))
lines.append("旧版多出的中间段（%d 字）：%s" % (len(mid_a), mid_a[:400]))
lines.append("新版多出的中间段（%d 字）：%s" % (len(mid_b), mid_b[:400]))
lines.append("上下文锚点（公共前缀末尾 40 字）：…%s" % ta[max(0, lo - 40):lo])

lines.append("")
lines.append("=== 元数据 ===")
for tag, p in (("旧", OLDF), ("新", NEWF)):
    m = meta(p)
    lines.append("%s版：" % tag)
    for k in ("Title", "Author", "Subject", "Creator", "Producer", "CreationDate"):
        lines.append("   %-13s = %s" % (k, (m[k] or "(空)")[:70]))

lines.append("")
lines.append("=== 关键句（在归一化正文里找，不受空格影响）===")
for key in ("按没按过", "原始状态", "5～9档显示门控", "上报的是按没按过"):
    kk = norm(key)
    lines.append("  新版含 %-14s : %s    旧版含 : %s" % (key, kk in tb, kk in ta))

open(os.path.join(PROJ, "dist", "cmp2.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("done")
