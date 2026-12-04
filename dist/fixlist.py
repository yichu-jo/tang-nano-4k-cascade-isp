import os
import re
import hashlib

PROJ = "D:/qoderproject/qiansai"
LISTF = PROJ + "/" + u"\u63d0\u4ea4\u4ef6/\u6e05\u5355.txt"
ARCHDIR = PROJ + "/archive_desktop"
WRONG = u"\u7a7a\u6d1e\u5f52\u56e0\u672a\u518c\u4e3e"     # mis-typed 册举
RIGHT = u"\u7a7a\u6d1e\u5f52\u56e0\u672a\u524d\u4e3e"     # placeholder, fixed below
RIGHT = u"\u7a7a\u6d1e\u5f52\u56e0\u672a\u7a77\u4e3e"     # 空洞归因未穷举
log = []

# 1. rename the archive file created with the wrong word
for n in os.listdir(ARCHDIR):
    if WRONG in n:
        src = os.path.join(ARCHDIR, n)
        dst = os.path.join(ARCHDIR, n.replace(WRONG, RIGHT))
        os.rename(src, dst)
        log.append("renamed archive -> %s" % dst)

# 2. fix the two 册举 occurrences inside the manifest note
t = open(LISTF, encoding="utf-8").read()
n1 = t.count(u"\u518c\u4e3e")
t = t.replace(u"\u518c\u4e3e\u53e3\u5f84", u"\u7a77\u4e3e\u53e3\u5f84").replace(WRONG, RIGHT)
n2 = t.count(u"\u518c\u4e3e")
open(LISTF, "w", encoding="utf-8").write(t)
log.append("manifest ci-count %d -> %d" % (n1, n2))

# 3. re-verify every file listed in the manifest still matches its recorded md5/size
sub = PROJ + "/" + u"\u63d0\u4ea4\u4ef6"


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


pat = re.compile(r"(\S+\.(?:pdf|rar|mp4|jpg|png))\s+([\d,]+) B\s+md5=([0-9a-f]{32})")
for m in pat.finditer(t):
    name, size, want = m.group(1), int(m.group(2).replace(",", "")), m.group(3)
    rel = name.replace("提交件/", "").replace("\\", "/")
    p = os.path.join(sub, rel)
    if not os.path.exists(p):
        # manifest stores "提交件/xxx" with a trailing path only
        cand = PROJ + "/" + name
        p = cand if os.path.exists(cand) else None
    if p is None:
        log.append("MISSING  %s" % name)
        continue
    got = md5(p)
    sz = os.path.getsize(p)
    log.append("%-6s %-58s %d/%d B  nlink=%d" % ("OK" if (got == want and sz == size) else "DIFF",
                                                 os.path.basename(name), sz, size, os.stat(p).st_nlink))

open(PROJ + "/dist/fixlist.txt", "w", encoding="utf-8").write("\n".join(log) + "\n")
print("done")
