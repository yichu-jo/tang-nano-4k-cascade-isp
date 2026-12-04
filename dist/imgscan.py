import re
import json

REP = "D:/qoderproject/qiansai/report"
OUT = "D:/qoderproject/qiansai/dist/imgscan.json"
PAIRS = [("OLD", REP + "/_old.pdf"), ("NEW", REP + "/_new.pdf")]

IMG_RE = re.compile(r"/Subtype\s*/Image")


def scan(path):
    txt = open(path, "rb").read().decode("latin-1", "replace")
    rows = []
    for m in IMG_RE.finditer(txt):
        win = txt[max(0, m.start() - 260):m.end() + 260]
        w = re.search(r"/Width\s+(\d+)", win)
        h = re.search(r"/Height\s+(\d+)", win)
        f = re.search(r"/Filter\s*/([A-Za-z0-9]+)", win)
        bpc = re.search(r"/BitsPerComponent\s+(\d+)", win)
        sm = re.search(r"/SMask\s+(\d+)\s+0", win)
        cs = re.search(r"/ColorSpace\s*/([A-Za-z0-9]+)", win)
        rows.append({
            "w": int(w.group(1)) if w else 0,
            "h": int(h.group(1)) if h else 0,
            "bpc": int(bpc.group(1)) if bpc else 0,
            "filter": f.group(1) if f else "?",
            "cs": cs.group(1) if cs else "?",
            "has_smask_ref": sm is not None,
        })
    return rows


out = {}
for tag, path in PAIRS:
    rows = scan(path)
    big = [r for r in rows if r["w"] * r["h"] >= 5000]
    out[tag] = {
        "n_subtype_image": len(rows),
        "n_smask_carriers": sum(1 for r in rows if r["has_smask_ref"]),
        "n_big_photos": len(big),
        "big": sorted([(r["w"], r["h"], r["filter"], r["cs"]) for r in big], reverse=True),
        "small": sorted([(r["w"], r["h"], r["bpc"], r["filter"]) for r in rows if r["w"] * r["h"] < 5000]),
    }

open(OUT, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))
print("done")
