import io, os, re, shutil, hashlib

PROJ = "D:/qoderproject/qiansai"
SRC = PROJ + "/\u6280\u672f\u6587\u6863_v1.pdf"
DST = PROJ + "/report/\u6280\u672f\u6587\u6863_v1.pdf"
SUB = PROJ + "/\u63d0\u4ea4\u4ef6/\u5d4c\u8d5b\u6280\u672f\u6587\u6863-FPGA\u5b9e\u65f6\u56fe\u50cf\u9884\u5904\u7406\u52a0\u901f\u7cfb\u7edf.pdf"
ARCH = PROJ + "/archive_desktop/\u6280\u672f\u6587\u6863_20261104_WPS\u7248_README\u8282\u53f7\u7b14\u8bef.pdf"
LIST = PROJ + "/\u63d0\u4ea4\u4ef6/\u6e05\u5355.txt"
OLD = "bb2e487e2eb6ed916989a5470ca4d83b"
V3 = PROJ + "/dist/final_v3.txt"
NEW = PROJ + "/dist/newpdf_check.txt"


def md5(p):
    return hashlib.md5(io.open(p, "rb").read()).hexdigest()


log = []
v3 = io.open(V3, encoding="utf-8").read()
nw = io.open(NEW, encoding="utf-8").read()
gates = [
    ("MediaBox count=25 distinct sizes=[(595.3, 841.9)]", "25 \u9875\u5168 A4"),
    ("MISSING from pdf: 0  ''", "\u4e0e docx \u96f6\u4e22\u5b57"),
    ("FontDescriptor=5  embedded(FontFile*)=5  NOT embedded=[]", "\u5b57\u4f53 5/5 \u5185\u5d4c"),
]
reasons = [why for needle, why in gates if needle not in v3]
for needle, why in (("README \u7b2c 1 \u8282' = True", "\u672a\u8bc1\u660e\u65b0\u53e5\u5df2\u8fdb PDF"),
                    ("README \u7b2c 2 \u8282' = False", "\u672a\u8bc1\u660e\u65e7\u53e5\u5df2\u6d88\u9664"),
                    ("LTFigure \u4e2a\u6570=38", "\u56fe\u5f62\u4e0d\u662f 38")):
    if needle not in nw:
        reasons.append(why)
cur = md5(SUB)
if cur != OLD:
    reasons.append("\u63d0\u4ea4\u4ef6\u5f53\u524d md5=%s \u4e0e\u9884\u671f\u65e7\u503c\u4e0d\u7b26" % cur)
if md5(DST) != OLD:
    reasons.append("report \u5f53\u524d md5 \u4e0e\u9884\u671f\u65e7\u503c\u4e0d\u7b26")
if reasons:
    log.append("\u62d2\u7edd\u6267\u884c\uff1a" + "\uff1b".join(reasons))
else:
    log.append("\u5224\u636e\u5168\u8fc7\uff0825\u9875A4 / \u96f6\u4e22\u5b57 / \u5b57\u4f53\u5185\u5d4c / 38\u56fe / \u65b0\u53e5\u5728\u65e7\u53e5\u6ca1\uff09\uff0c\u5f00\u59cb\u6362\u4ef6\u3002")
    new_md5 = md5(SRC)
    new_size = os.path.getsize(SRC)
    if not os.path.exists(ARCH):
        os.link(SUB, ARCH)
    log.append("\u65e7\u7248\u7559\u6863 -> %s md5=%s size=%d nlink=%d"
               % (os.path.basename(ARCH), md5(ARCH), os.path.getsize(ARCH), os.stat(ARCH).st_nlink))
    os.remove(DST)
    shutil.move(SRC, DST)
    log.append("report \u5df2\u66ff\u6362\uff1amd5=%s size=%d" % (md5(DST), os.path.getsize(DST)))
    os.remove(SUB)
    os.link(DST, SUB)
    ok = os.stat(SUB).st_nlink == 2 and md5(SUB) == md5(DST) == new_md5
    log.append("\u63d0\u4ea4\u4ef6\u91cd\u5efa\uff1amd5=%s size=%d nlink=%d \u4e00\u81f4=%s"
               % (md5(SUB), os.path.getsize(SUB), os.stat(SUB).st_nlink, ok))
    txt = io.open(LIST, encoding="utf-8").read()
    pat = re.compile(r"(\u5d4c\u8d5b\u6280\u672f\u6587\u6863-FPGA\u5b9e\u65f6\u56fe\u50cf\u9884\u5904\u7406\u52a0\u901f\u7cfb\u7edf\.pdf\s+)[\d,]+ B\s+md5=" + OLD + r"\s+\u94fe\u63a5\u6570=\d")
    if not pat.search(txt):
        log.append("\u505c\u6b62\uff1a\u6e05\u5355\u91cc\u6ca1\u627e\u5230\u65e7\u7684\u6280\u672f\u6587\u6863\u884c")
    elif not ok:
        log.append("\u505c\u6b62\uff1a\u786c\u94fe\u63a5\u4e0d\u4e00\u81f4\uff0c\u4e0d\u6539\u6e05\u5355")
    else:
        txt = pat.sub(lambda m: m.group(1) + "%d B  md5=%s  \u94fe\u63a5\u6570=2" % (new_size, new_md5), txt)
        note = ("\n\u6280\u672f\u6587\u6863 2026-11-04 \u7b2c\u4e8c\u8f6e\u6362\u7248\uff1a\u6b63\u6587\u552f\u4e00\u6539\u52a8\u662f \u00a72.2.3\uff088\uff09\u672b\u5c3e"
                "\u628a\u201c\u5b8c\u6574\u63a8\u6f14\u5199\u5728\u4ee3\u7801\u5305 README \u7b2c 2 \u8282\u201d\u6539\u4e3a\u201c\u7b2c 1 \u8282\u201d"
                "\uff08\u63a8\u6f14\u5b9e\u9645\u5728 README \u7b2c 1 \u8282\uff0c\u7b2c 2 \u8282\u662f\u76ee\u5f55\u804c\u8d23\uff09\u3002"
                "25 \u9875 A4 \u4e0d\u53d8\u3001\u4e0e docx \u96f6\u4e22\u5b57\u3001\u5b57\u4f53 5/5 \u5185\u5d4c\u300138 \u56fe\u9f50\u5907\uff1b"
                "\u65e7\u7248\uff08`bb2e487e2e\u2026`\uff09\u7559\u6863 archive_desktop/\u3002\u540c\u65e5\u4ee3\u7801\u5305\u4e5f\u6362\u8fc7\u4e00\u7248"
                "\uff08README \u4e24\u5904\u53e3\u5f84\uff0c\u89c1\u4e0a\u9762\u4ee3\u7801\u5305\u90a3\u884c\uff09\u3002\n")
        if "2026-11-04 \u7b2c\u4e8c\u8f6e\u6362\u7248" not in txt:
            txt = txt.rstrip("\n") + "\n" + note
        io.open(LIST, "w", encoding="utf-8").write(txt)
        log.append("\u6e05\u5355\u5df2\u66f4\u65b0\uff1amd5 %s -> %s\uff0c\u5b57\u8282 %d" % (OLD, new_md5, new_size))
    root_left = os.path.exists(SRC)
    log.append("\u6839\u76ee\u5f55\u6b8b\u7559\u540c\u540d\u4ef6=%s" % root_left)

io.open(PROJ + "/dist/swap_pdf3.txt", "w", encoding="utf-8").write("\n".join(log) + "\n")
print("done")
