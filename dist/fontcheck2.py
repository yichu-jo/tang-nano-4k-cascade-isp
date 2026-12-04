import re
import json

REP = "D:/qoderproject/qiansai/report"
OUT = "D:/qoderproject/qiansai/dist/fontcheck2.json"
PAIRS = [("OLD", REP + "/_old.pdf"), ("NEW", REP + "/_new.pdf")]

OBJ_RE = re.compile(r"(\d+)\s+0\s+obj(.*?)endobj", re.S)
FONT_KEYS = ("FontFile2", "FontFile3", "FontFile")


def report(path):
    txt = open(path, "rb").read().decode("latin-1", "replace")
    blocks = {}
    for m in OBJ_RE.finditer(txt):
        blocks[int(m.group(1))] = m.group(2)

    def find_file(body):
        for key in FONT_KEYS:
            if "/" + key in body:
                return key
        dm = re.search(r"FontDescriptor\s+(\d+)\s+0\s+R", body)
        if dm:
            sub = blocks.get(int(dm.group(1)), "")
            for key in FONT_KEYS:
                if "/" + key in sub:
                    return key
        df = re.search(r"DescendantFonts\s*\[(\s*)(\d+)\s+0\s+R", body)
        if df:
            sub = blocks.get(int(df.group(2)), "")
            return find_file(sub) or "none"
        return "none"

    fonts = []
    for num, body in blocks.items():
        if "/Type /Font" in body or "/Type/Font" in body:
            bm = re.search(r"/BaseFont\s*/([A-Za-z0-9+\-.]+)", body)
            sm = re.search(r"/Subtype\s*/([A-Za-z0-9]+)", body)
            fonts.append({
                "obj": num,
                "basefont": bm.group(1) if bm else "?",
                "subtype": sm.group(1) if sm else "?",
                "embedded": find_file(body),
            })
    fonts.sort(key=lambda f: f["obj"])
    return {
        "file": path.rsplit("/", 1)[-1],
        "n_fonts": len(fonts),
        "n_embedded": sum(1 for f in fonts if f["embedded"] != "none"),
        "fonts": fonts,
    }


out = {}
for tag, path in PAIRS:
    out[tag] = report(path)

open(OUT, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))
print("done")
