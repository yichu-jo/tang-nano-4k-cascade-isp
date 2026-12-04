import os
import re
import json

REP = "D:/qoderproject/qiansai/report"
PAIRS = [("OLD", REP + "/_old.pdf"), ("NEW", REP + "/_new.pdf")]
OUT = REP + "/../dist/fontcheck.json"

res = {}
for tag, path in PAIRS:
    raw = open(path, "rb").read()
    txt = raw.decode("latin-1", "replace")
    fonts = []
    i = txt.find("/Type /Font")
    pos = 0
    while True:
        j = txt.find("/BaseFont", pos)
        if j == -1:
            break
        m = re.match(r"/BaseFont\s*/([A-Za-z0-9+\-_.]+)", txt[j:j + 120])
        name = m.group(1) if m else "?"
        seg = txt[j:j + 900]
        embed = "no"
        if "/FontFile2" in seg:
            embed = "TrueType"
        elif "/FontFile" in seg and "/FontFile3" not in seg:
            embed = "Type1"
        elif "/FontFile3" in seg:
            embed = "CFF/OpenType"
        subtype = ""
        k = re.match(r"/Subtype\s*/([A-Za-z0-9]+)", seg)
        if k:
            subtype = k.group(1)
        if name not in [f[0] for f in fonts]:
            fonts.append((name, embed, subtype))
        pos = j + 9
    res[tag] = {
        "bytes": os.path.getsize(path),
        "font_objects": len(fonts),
        "fonts": fonts,
        "count_image_xobjects": len(re.findall(r"/Subtype\s*/Image", txt)),
        "count_fontfile2": txt.count("/FontFile2"),
        "count_fontfile3": txt.count("/FontFile3"),
        "producer_words": sorted(set(re.findall(r"Producer\s*\(([^)]{0,60})", txt))),
    }

open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
print("ok")
