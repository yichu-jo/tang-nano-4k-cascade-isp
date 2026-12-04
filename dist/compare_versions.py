import os, re, hashlib
from pdfminer.high_level import extract_pages, extract_text

PROJ = r"D:/qoderproject/qiansai"
BASE = os.path.join(PROJ, "提交件", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf")
CANDS = [os.path.join(PROJ, "report", "_exp_out.pdf"),
         os.path.join(PROJ, "report", "技术文档_v1.pdf")]
MD = os.path.join(PROJ, "report", "技术文档草稿_v1.md")
HAN = re.compile(r"[一-鿿]")


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pages_of(p):
    """单次解析整本 PDF，按页拼文本（逐页再解析 25 次太慢）。"""
    res = []
    for elems in extract_pages(p):
        buf = []
        for e in elems:
            get = getattr(e, "get_text", None)
            if callable(get):
                buf.append(get())
        res.append("".join(buf))
    return res


lines = []
base_md5 = md5(BASE)
new = None
for c in CANDS:
    if os.path.isfile(c) and md5(c) != base_md5:
        new = c
        break
if new is None:
    lines.append("新 PDF 还没就位（%s 仍是原版内容或不存在），先只出原版档案。" % ", ".join(CANDS))
else:
    lines.append("对比对象：原版=%s\n         新版=%s" % (BASE, new))

bpages = pages_of(BASE)
lines.append("")
lines.append("=== 原版逐页首行 ===")
for i, s in enumerate(bpages, 1):
    flat = " ".join(s.split())
    lines.append("p%-3d %s" % (i, flat[:56]))
caps = []
for i, s in enumerate(bpages, 1):
    for m in re.findall(r"图\s*([23]-\d)", s):
        tag = "图 " + m
        if tag not in [c[0] for c in caps]:
            caps.append((tag, i))
lines.append("")
lines.append("=== 原版图号首次出现的页 ===")
lines.append(", ".join("%s@p%d" % (t, p) for t, p in caps))

if new is not None:
    npages = pages_of(new)
    lines.append("")
    lines.append("=== 新版逐页首行（* 表示与原版同页首行不同）===")
    for i in range(max(len(bpages), len(npages))):
        bt = " ".join(bpages[i].split()) if i < len(bpages) else "(无此页)"
        nt = " ".join(npages[i].split()) if i < len(npages) else "(无此页)"
        mark = "  " if bt[:40] == nt[:40] else "* "
        lines.append("p%-3d %s新版: %s" % (i + 1, mark, nt[:56]))
        if mark == "* ":
            lines.append("        原版: %s" % bt[:56])
    ncap = []
    for i, s in enumerate(npages, 1):
        for m in re.findall(r"图\s*([23]-\d)", s):
            tag = "图 " + m
            if tag not in [c[0] for c in ncap]:
                ncap.append((tag, i))
    lines.append("")
    lines.append("=== 图号所在页对照（原版 -> 新版）===")
    moved = 0
    for t, p in caps:
        q = dict(ncap).get(t)
        flag = "" if q == p else "  <== 变动"
        if q != p:
            moved += 1
        lines.append("%s：p%s -> p%s%s" % (t, p, q, flag))
    lines.append("图号页码变动的个数 = %d" % moved)

    btxt = [l.strip() for l in "".join(bpages).split("\n") if l.strip()]
    ntxt = [l.strip() for l in "".join(npages).split("\n") if l.strip()]
    sb, sn = set(btxt), set(ntxt)
    only_new = [l for l in ntxt if l not in sb]
    only_old = [l for l in btxt if l not in sn]
    lines.append("")
    lines.append("=== 文本行差异 ===")
    lines.append("新版有、原版无（%d 行）：" % len(only_new))
    for l in only_new[:15]:
        lines.append("  + " + l[:120])
    lines.append("原版有、新版无（%d 行）：" % len(only_old))
    for l in only_old[:15]:
        lines.append("  - " + l[:120])

    md_src = open(MD, encoding="utf-8").read()
    lines.append("")
    lines.append("=== 源稿 ===")
    lines.append("源稿汉字总数 = %d" % len(HAN.findall(md_src)))
    lines.append("新版 PDF 汉字总数 = %d，原版 PDF 汉字总数 = %d" % (len(HAN.findall("".join(npages))), len(HAN.findall("".join(bpages)))))
    lines.append("页数：原版 %d，新版 %d" % (len(bpages), len(npages)))
    lines.append("字节/md5：原版 %d / %s，新版 %d / %s" % (os.path.getsize(BASE), base_md5, os.path.getsize(new), md5(new)))

open(os.path.join(PROJ, "dist", "compare_versions.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("ok")
