import os
import re
import shutil
import hashlib

PROJ = "D:/qoderproject/qiansai"
SRC = PROJ + "/" + u"\u6280\u672f\u6587\u6863_v1.pdf"          # freshly exported by the user, repo root
DST = PROJ + "/report/" + u"\u6280\u672f\u6587\u6863_v1.pdf"   # canonical repo name
SUB = PROJ + "/" + u"\u63d0\u4ea4\u4ef6" + "/" + u"\u5d4c\u8d5b\u6280\u672f\u6587\u6863-FPGA\u5b9e\u65f6\u56fe\u50cf\u9884\u5904\u7406\u52a0\u901f\u7cfb\u7edf.pdf"
LISTF = PROJ + "/" + u"\u63d0\u4ea4\u4ef6" + "/" + u"\u6e05\u5355.txt"
ARCH = PROJ + "/archive_desktop/" + u"\u6280\u672f\u6587\u6863_20261103_WPS\u7248_\u7a7a\u6d1e\u5f52\u56e0\u672a\u518c\u4e3e.pdf"
OLD_MD5 = "756c2274e5f5d8ecec62fa91266c08b7"
V2 = PROJ + "/dist/final_v2.txt"
V3 = PROJ + "/dist/final_v3.txt"
LOG = PROJ + "/dist/swap_v2.txt"


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


log = []
v2 = open(V2, encoding="utf-8").read()
v3 = open(V3, encoding="utf-8").read()

reasons = []
if "MISSING from pdf: 0" not in v3:
    reasons.append("v3 no zero-loss proof")
if "sizes=[(595.3, 841.9)]" not in v3 or "MediaBox count=25" not in v3:
    reasons.append("v3 page/size gate")
if "NOT embedded=[]" not in v3:
    reasons.append("v3 font gate")
if "PDF out-of-bounds figures=[]" not in v2 or "zero/negative-size figures=[]" not in v2:
    reasons.append("v2 figure gate")
if "LTFigure total=38" not in v2:
    reasons.append("v2 figure count")
hit_false = re.findall(r"MARK HIT=False.*", v2)
neg_false = re.findall(r"NEG ABSENT=False.*", v2)
if hit_false or neg_false:
    reasons.append("v2 marker failures %s %s" % (hit_false, neg_false))
for k in ("uart_log_20261031", "154043", "161618"):
    if ("%s *absent*" % k) in v2:
        reasons.append("stale citation " + k)
if os.path.getsize(SRC) > 50 * 1024 * 1024:
    reasons.append("over 50 MB")

# show Info keys of the new file
raw = open(SRC, "rb").read().decode("latin-1", "replace")
info = re.search(r"/Producer[^\n]{0,60}|\(Creator[^\n]{0,60}|\(Author[^\n]{0,60}", raw)
m = re.findall(r"\((?:þÿ)?[^)]{0,40}\)", raw[raw.rfind(b" trailer".decode("latin-1")):] if False else "")
log.append("info-ish: %s" % (m,))
for key in ("Title", "Author", "Subject", "Keywords", "Creator", "Producer"):
    mm = re.search(r"/%s\s*(\((?:[^)]*)\)|<[0-9A-Fa-f]+>)" % key, raw)
    log.append("INFO %-9s %s" % (key, (mm.group(1)[:70] if mm else "absent")))

if reasons:
    log.append("REFUSE: " + " ; ".join(reasons))
else:
    log.append("GATES PASS, swapping.")
    want = md5(SRC)
    cur = md5(SUB)
    if cur != OLD_MD5:
        log.append("STOP: submission md5=%s != expected %s" % (cur, OLD_MD5))
    else:
        if not os.path.exists(ARCH):
            os.link(SUB, ARCH)
        log.append("archive=%s size=%d md5=%s nlink=%d" % (os.path.basename(ARCH), os.path.getsize(ARCH), md5(ARCH), os.stat(ARCH).st_nlink))
        os.remove(DST)
        shutil.move(SRC, DST)
        log.append("report dst size=%d md5=%s" % (os.path.getsize(DST), md5(DST)))
        os.remove(SUB)
        os.link(DST, SUB)
        st = os.stat(SUB)
        ok = (st.st_nlink == 2 and md5(SUB) == md5(DST) == want)
        log.append("submission nlink=%d size=%d md5=%s match=%s" % (st.st_nlink, os.path.getsize(SUB), md5(SUB), ok))
        if ok:
            txt = open(LISTF, encoding="utf-8").read()
            pat = re.compile(r"md5=" + OLD_MD5)
            txt2 = pat.sub("md5=" + want, txt)
            txt2 = txt2.replace("3074016 B", "%d B" % os.path.getsize(SUB))
            note = (u"\n\u6280\u672f\u6587\u6863 2026-11-04 \u6362\u7248\uff08\u7b2c\u4e8c\u8f6e\uff09\uff1a\u6b63\u6587\u6539 9 \u5904\u2014\u2014"
                    u"\u00a7 2.2.3\uff088\uff09\u7a7a\u6d1e\u5f52\u56e0\u6539\u4e3a\u518c\u4e3e\u53e3\u5f84\uff08\u5305\u5185 12 \u4efd\u65e5\u5fd7\uff0c"
                    u"\u2265 1 s \u7684\u7a7a\u6d1e 964 \u5904\u3001\u5176\u4e2d 963 \u5904\u6062\u590d\u540e\u9996\u5305\u62a5 60/61\uff0c"
                    u"\u5168\u5305 `fps = 0` \u53ea\u6709 21 \u884c\u5e76\u5168\u5728 200126 \u884c 8771~8791\uff09\uff1b"
                    u"\u5220\u6389\u4e86\u5f15\u7528\u672a\u6253\u5305\u65e5\u5fd7\uff0810-31 \u90a3\u6279\uff09\u7684\u53e5\u5b50\uff1b"
                    u"\u00a7 3.3\uff082\uff09\u8865 build 68 \u7801\u6d41 MD5 \u4e0e reports_b68 \u8def\u5f84\uff1b\u00a7 1.4 \u5f15\u811a\u8868 PIXCLK \u53e3\u5f84\u3001"
                    u"106 kbps\u300127 000 000\u3001\u6807\u5fd7\u683c\u3001\u5f2f\u5f15\u53f7\u3001\u6863\u4f4d\u8865\u96f6\u5171 6 \u5904\u3002"
                    u"25 \u9875\u4e0d\u53d8\u3001A4 \u4e0d\u53d8\u3001\u56fe\u5f62 38 \u4e2a\u4e0d\u8d8a\u754c\u3001\u5b57\u4f53 5/5 \u5185\u5d4c\u3001"
                    u"docx \u2192 PDF \u96f6\u4e22\u5b57\uff1b\u4e0a\u4e00\u7248\uff08md5 756c\u2026\uff09\u7559\u6863 archive_desktop/\u3002\n")
            if "2026-11-04" not in txt2:
                txt2 = txt2.rstrip("\n") + note
            open(LISTF, "w", encoding="utf-8").write(txt2)
            log.append("manifest updated: %s / %d B" % (want, os.path.getsize(SUB)))

open(LOG, "w", encoding="utf-8").write("\n".join(log) + "\n")
print("done")
