import re
import json

REP = "D:/qoderproject/qiansai/report"
OUT = "D:/qoderproject/qiansai/dist/imgobj.json"
PAIRS = [("OLD", REP + "/_old.pdf"), ("NEW", REP + "/_new.pdf")]

OBJ_RE = re.compile(r"(\d+)\s+0\s+obj(.{0,600}?)endobj", re.S)


def inventory(path):
    txt = open(path, "rb").read().decode("latin-1", "replace")
    rows = []
    for m in OBJ_RE.finditer(txt):
        body = m.group(2)
        if "/Subtype/Image" not in re.sub(r"\s+", "", body):
            continue
        w = re.search(r"/Width\s+(\d+)", body)
        h = re.search(r"/Height\s+(\d+)", body)
        f = re.search(r"/Filter\s*/([A-Za-z0-9]+)", body)
        bpc = re.search(r"/BitsPerComponent\s+(\d+)", body)
        cs = re.search(r"/ColorSpace\s*/([A-Za-z0-9]+)", body)
        smask = re.search(r"/SMask\s+(\d+)\s+0\s+R", body)
        rows.append({
            "obj": int(m.group(1)),
            "w": int(w.group(1)) if w else 0,
            "h": int(h.group(1)) if h else 0,
            "filter": f.group(1) if f else "?",
            "bpc": int(bpc.group(1)) if bpc else 0,
            "cs": cs.group(1) if cs else "?",
            "smask_of": smask.group(1) if smask else None,
        })
    return rows


res = {}
for tag, path in PAIRS:
    res[tag] = inventory(path)

for tag in res:
    res[tag] = sorted(res[tag], key=lambda r: r["obj"])

open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
print("done")
