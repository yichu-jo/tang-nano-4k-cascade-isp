import json
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTFigure, LTPage

PROJ = "D:/qoderproject/qiansai"
PAIRS = [("OLD", PROJ + "/archive_desktop/技术文档_20261031_Word版_串口口径未补.pdf"),
         ("NEW", PROJ + "/提交件/嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")]
OUT = PROJ + "/dist/figlayout.txt"

L = []
data = {}
for tag, path in PAIRS:
    pages = []
    for pageno, elems in enumerate(extract_pages(path), start=1):
        if not isinstance(elems, LTPage):
            continue
        pw, ph = elems.width, elems.height
        figs = []
        for e in elems:
            if isinstance(e, LTFigure):
                figs.append(tuple(round(v, 1) for v in e.bbox))
        bad = []
        for bb in figs:
            x0, y0, x1, y1 = bb
            if x1 - x0 <= 2 or y1 - y0 <= 2:
                bad.append(("太小", bb))
            elif x1 > pw + 1 or x0 < -1 or y1 > ph + 1 or y0 < -1:
                bad.append(("出界", bb))
        pages.append({"page": pageno, "size": (round(pw, 1), round(ph, 1)), "n_fig": len(figs),
                      "figs": figs, "bad": bad})
    data[tag] = pages

L.append("=== 逐页图形（LTFigure）计数 ===")
L.append("页  旧图形数  新图形数  新版页面宽x高  新版异常")
for o, n in zip(data["OLD"], data["NEW"]):
    flag = ""
    if o["n_fig"] != n["n_fig"]:
        flag += " 数量差%+d" % (n["n_fig"] - o["n_fig"])
    if n["bad"]:
        flag += " 异常=%s" % n["bad"]
    L.append("p%-3d %-9d %-9d %-16s%s" % (n["page"], o["n_fig"], n["n_fig"], str(n["size"]), flag or "  ok"))

to = sum(p["n_fig"] for p in data["OLD"])
tn = sum(p["n_fig"] for p in data["NEW"])
L.append("")
L.append("图形对象合计：旧 %d / 新 %d" % (to, tn))
sizes_old = sorted({p["size"] for p in data["OLD"]})
sizes_new = sorted({p["size"] for p in data["NEW"]})
L.append("页面尺寸集合：旧 %s / 新 %s" % (sizes_old, sizes_new))
bad_new = [(p["page"], p["bad"]) for p in data["NEW"] if p["bad"]]
L.append("新版越界/零尺寸图形：%s" % (bad_new if bad_new else "无"))
small = [(p["page"], f) for p in data["NEW"] for f in p["figs"] if (f[2] - f[0]) < 40 or (f[3] - f[1]) < 40]
L.append("新版小于40pt的图形（可能是被压扁的图）：%s" % (small if small else "无"))

open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
print("done")
