# -*- coding: utf-8 -*-
"""收尾 archive_c：C 盘残留只在"字节数+md5 都与 D 盘副本一致"时才删，且先解只读属性。
任何一项不符就保留该文件并报告。"""
import os, hashlib, stat

SRC = "C:/Users/23151/Documents/deepseek-harness/default-workspace/tangnano4k_image_preproc"
DST = "D:/qoderproject/qiansai/archive_c/tangnano4k_image_preproc"


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


log, deleted, kept = [], [], []
for dp, dns, fns in os.walk(SRC, topdown=False):
    for fn in fns:
        p = os.path.join(dp, fn)
        rel = os.path.relpath(p, SRC).replace("\\", "/")
        q = os.path.join(DST, rel.replace("/", os.sep))
        if not os.path.isfile(q):
            kept.append((rel, "D 盘没有这个文件"))
            continue
        if os.path.getsize(p) != os.path.getsize(q):
            kept.append((rel, "字节数不符 C=%d D=%d" % (os.path.getsize(p), os.path.getsize(q))))
            continue
        if md5(p) != md5(q):
            kept.append((rel, "md5 不符"))
            continue
        try:
            os.chmod(p, stat.S_IWRITE)
            os.unlink(p)
            deleted.append(rel)
        except OSError as e:
            kept.append((rel, "删除失败 " + str(e)[:60]))

for dp, dns, fns in os.walk(SRC, topdown=False):
    try:
        os.rmdir(dp)
    except OSError:
        pass

log.append("已删（D 盘有逐字节相同副本）%d 个" % len(deleted))
log.append("保留 %d 个" % len(kept))
for k, why in kept:
    log.append("  保留 %s —— %s" % (k, why))
log.append("C 盘源目录还在吗：%s" % os.path.isdir(SRC))
if os.path.isdir(SRC):
    rest = [os.path.relpath(os.path.join(a, b), SRC).replace("\\", "/")
            for a, _, fs in os.walk(SRC) for b in fs]
    log.append("残留文件：%s" % (rest or "无（只剩空目录）"))
open("dist/archive_c_clean.txt", "w", encoding="utf-8").write("\n".join(log))
print("deleted", len(deleted), "kept", len(kept), "src_exists", os.path.isdir(SRC))
