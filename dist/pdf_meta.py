import os

PROJ = r"D:/qoderproject/qiansai"
raw = open(os.path.join(PROJ, "report", "技术文档_v1.pdf"), "rb").read()
out = []
for key in (b"Title", b"Author", b"Creator", b"Producer"):
    i = raw.find(key)
    while i != -1:
        j = raw.find(b"(", i)
        if j == -1 or j - i > 20:
            i = raw.find(key, i + 1)
            continue
        depth = 0
        k = j
        end = -1
        while k < len(raw):
            b = raw[k:k + 1]
            if b == b"\\":
                k += 2
                continue
            if b == b"(":
                depth += 1
            elif b == b")":
                depth -= 1
                if depth == 0:
                    end = k
                    break
            k += 1
        if end == -1:
            break
        body = raw[j + 1:end]
        if body[:2] == b"\xfe\xff":
            val = body[2:].decode("utf-16-be", "replace")
            enc = "UTF-16BE"
        else:
            val = body.decode("latin-1", "replace")
            enc = "明文"
        out.append("%s [%s] len=%d -> %s" % (key.decode(), enc, len(body), val))
        i = raw.find(key, end + 1)

out.append("")
for w in ("大学", "学院", "学校", "姓名", "学号", "老师", "指导"):
    n = 0
    for line in out:
        if w in line:
            n += 1
    out.append("上面解出的元数据里含 %-4s : %d 条" % (w, n))
open(os.path.join(PROJ, "dist", "pdf_meta_decoded.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
print("ok")
