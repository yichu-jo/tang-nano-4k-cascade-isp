import io, re

MD = "D:/qoderproject/qiansai/report/\u6280\u672f\u6587\u6863\u8349\u7a3f_v1.md"
lines = io.open(MD, encoding="utf-8").read().split("\n")

heads = set()
for ln in lines:
    m = re.match(r"^#{1,6}\s*([0-9]+(?:\.[0-9]+)*)", ln.strip())
    if m:
        heads.add(m.group(1))
    m2 = re.match(r"^#{1,6}\s*([0-9AB][0-9.]*[0-9AB\.]?)", ln.strip())
    if m2:
        heads.add(m2.group(1).rstrip("."))

# bold sub-items like **（2）标题**  -> record per current top section
subs = {}
cur = None
for i, ln in enumerate(lines):
    mh = re.match(r"^#{1,6}\s*([0-9]+(?:\.[0-9]+)*)", ln.strip())
    if mh:
        cur = mh.group(1)
        subs.setdefault(cur, set())
    mb = re.search(r"^\*\*\uff08(\d+)\uff09", ln.strip()) or re.search(r"\*\*\uff08(\d+)\uff09", ln[:12])
    if mb and cur:
        subs[cur].add(mb.group(1))

out = ["\u6807\u9898\u7f16\u53f7\u96c6\u5408: " + ", ".join(sorted(heads))]
out.append("\u5404\u6807\u9898\u4e0b\u7684\uff08k\uff09\u5b50\u6761: " + "; ".join(
    "%s=[%s]" % (k, ",".join(sorted(v))) for k, v in sorted(subs.items()) if v))
out.append("")
bad = []
refs = 0
for i, ln in enumerate(lines):
    if ln.strip().startswith("#"):
        continue
    for m in re.finditer(r"(?:\u89c1|\u6309|\u5728|\u4ece)?\s*([0-9]+(?:\.[0-9]+){1,2})(?:\uff08(\d+)\uff09)?", ln):
        sec, sub = m.group(1), m.group(2)
        refs += 1
        cands = {sec}
        while "." in sec:
            sec2 = sec.rsplit(".", 1)[0]
            cands.add(sec2)
            sec = sec2
        hit = None
        for c in cands:
            if c in heads:
                hit = c
                break
        note = ""
        if hit is None:
            bad.append("L%d \u65e0\u6807\u9898\u53ef\u5bf9\u5e94\uff1a%s\uff08\u4e0a\u4e0b\u6587\uff1a...%s\uff09"
                       % (i + 1, m.group(0).strip(), ln[max(0, m.start() - 12):m.end() + 8]))
        elif sub and hit in subs and sub not in subs[hit]:
            bad.append("L%d \u5b50\u6761\u53f7\u5bf9\u4e0d\u4e0a\uff1a%s \u7684\uff08%s\uff09\u4e0d\u5b58\u5728\uff0c\u5b9e\u6709 %s"
                       % (i + 1, hit, sub, sorted(subs[hit])))
out.append("\u6570\u5b57\u578b\u5f15\u7528\u603b\u6570=%d" % refs)
out.append("\u5f02\u5e38 %d \u6761:" % len(bad))
out.extend(bad)
io.open("D:/qoderproject/qiansai/dist/xref.txt", "w", encoding="utf-8").write("\n".join(out) + "\n")
print("done")
