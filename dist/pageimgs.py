import json
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import resolve1, resolve_all as resolve

REP = "D:/qoderproject/qiansai/report"
OUT = "D:/qoderproject/qiansai/dist/pageimgs.json"
PAIRS = [("OLD", REP + "/_old.pdf"), ("NEW", REP + "/_new.pdf")]


def collect(node, acc):
    obj = resolve(node)
    if "Kids" in obj:
        for kid in resolve(obj["Kids"]):
            collect(kid, acc)
    else:
        acc.append(obj)


def inventory(path):
    with open(path, "rb") as fh:
        doc = PDFDocument(PDFParser(fh))
        pages = []
        collect(doc.catalog["Pages"], pages)
        out = []
        for i, pg in enumerate(pages, start=1):
            names = []
            res = pg.get("Resources")
            if res is not None:
                xo = resolve(res).get("XObject")
                if xo is not None:
                    for key, ref in resolve(xo).items():
                        sub = resolve(ref)
                        st = str(sub.get("Subtype"))
                        w = int(sub.get("Width", 0))
                        h = int(sub.get("Height", 0))
                        kind = "img" if st == "/Image" else st.lstrip("/")
                        names.append("%s:%dx%d:%s" % (key, w, h, kind))
            out.append({"page": i, "n_img": sum(1 for x in names if ":img:" in x), "xo": sorted(names)})
        return out


res = {}
for tag, path in PAIRS:
    inv = inventory(path)
    res[tag] = {"pages": len(inv), "total_img": sum(p["n_img"] for p in inv), "per_page": inv}

old_map = {p["page"]: p["n_img"] for p in res["OLD"]["per_page"]}
new_map = {p["page"]: p["n_img"] for p in res["NEW"]["per_page"]}
res["diff"] = {str(k): [old_map.get(k, 0), new_map.get(k, 0)] for k in sorted(set(old_map) | set(new_map))
               if old_map.get(k, 0) != new_map.get(k, 0)}

open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
print("done")
