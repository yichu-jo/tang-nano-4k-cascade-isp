# -*- coding: utf-8 -*-
"""核对 archive_c 的跨盘搬迁：D 盘副本是否完整，C 盘还剩什么，只读属性是谁。"""
import os, hashlib

SRC = "C:/Users/23151/Documents/deepseek-harness/default-workspace/tangnano4k_image_preproc"
DST = "D:/qoderproject/qiansai/archive_c/tangnano4k_image_preproc"


def tree(root):
    m = {}
    if not os.path.isdir(root):
        return m
    for dp, _, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root).replace("\\", "/")
            try:
                m[rel] = (os.path.getsize(p), oct(os.stat(p).st_mode & 0o777), os.access(p, os.W_OK))
            except OSError as e:
                m[rel] = (None, "ERR:" + str(e)[:30], None)
    return m


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


a, b = tree(SRC), tree(DST)
L = ["C 盘剩余 %d 个 / D 盘副本 %d 个" % (len(a), len(b)), ""]
L.append("=== D 盘缺、C 盘还在（必须补拷）===")
miss = [k for k in a if k not in b]
L.append("\n".join("  %s  %s" % (k, a[k]) for k in miss) or "  无")
L.append("")
L.append("=== 两边都有的：字节数是否一致 ===")
bad = [k for k in a if k in b and a[k][0] != b[k][0]]
L.append("\n".join("  %s  C=%s D=%s" % (k, a[k][0], b[k][0]) for k in bad) or "  全部一致")
L.append("")
L.append("=== C 盘剩余文件的只读情况 ===")
for k, v in sorted(a.items()):
    L.append("  %-58s %10s  mode=%s 可写=%s" % (k, v[0], v[1], v[2]))
L.append("")
L.append("=== D 盘副本 md5 抽查（全部文件）===")
for k in sorted(b):
    p = os.path.join(DST, k.replace("/", os.sep))
    if k in a and a[k][0] == b[k][0]:
        L.append("  %-58s %s" % (k, md5(p)[:12]))
open("dist/move_check.txt", "w", encoding="utf-8").write("\n".join(L))
print("C剩", len(a), "D有", len(b), "D缺", len(miss), "字节不符", len(bad))
