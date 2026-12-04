import json
from pdfminer.high_level import extract_pages

REP = "D:/qoderproject/qiansai/report"
OUT = "D:/qoderproject/qiansai/dist/imgcmp.json"
PAIRS = [("OLD", REP + "/_old.pdf"), ("NEW", REP + "/_new.pdf")]


def inventory(path):
    pages = []
    for idx, elems in enumerate(extract_pages(path), start=1):
        items = []
        for e in elems:
            if e.__class__.__name__ == "LTImage":
                w = getattr(e, "width", 0)
                h = getattr(e, "height", 0)
                xt = getattr(e, "srcsize", None)
                items.append({
                    "w": round(w, 1),
                    "h": round(h, 1),
                    "src": list(xt) if xt else None,
                })
        if items:
            pages.append({"page": len(pages) + 1, "n": len(items), "items": items})
    return pages


res = {}
for tag, path in PAIRS:
    inv = inventory(path)
    res[tag] = {
        "total_images": sum(p["n"] for p in inv),
        "pages_with_images": len(inv),
        "detail": inv,
    }

# align page-by-page on the page index
old = {p["page"]: p["n"] for p in res["OLD"]["detail"]}
new = {p["page"]: p["n"] for p in res["NEW"]["detail"]}
res["page_count_diff"] = {
    str(k): [old.get(k, 0), new.get(k, 0)]
    for k in sorted(set(old) | set(new))
    if old.get(k, 0) != new.get(k, 0)
}

open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
print("done")
