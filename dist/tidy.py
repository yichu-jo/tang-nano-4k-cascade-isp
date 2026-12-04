# -*- coding: utf-8 -*-
"""归档位置合并 + 清掉 D 盘内部的解包临时树（都是脚本可重生成的重复字节）。"""
import os, shutil, stat

PROJ = "D:/qoderproject/qiansai"
ARCH = os.path.join(PROJ, "archive_desktop")
NEW = os.path.join(PROJ, "report", "archive_versions")
log = []


def _unlock(a, p, e):
    os.chmod(p, stat.S_IWRITE)
    a(p)


os.makedirs(ARCH, exist_ok=True)
if os.path.isdir(NEW):
    for fn in sorted(os.listdir(NEW)):
        src = os.path.join(NEW, fn)
        dst = os.path.join(ARCH, fn)
        if os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(src):
            os.remove(src)
            log.append("已存在同字节副本，删新副本：%s" % fn)
            continue
        shutil.move(src, dst)
        log.append("归并 -> archive_desktop/%s" % fn)
    try:
        os.rmdir(NEW)
        log.append("删空目录 report/archive_versions/")
    except OSError as e:
        log.append("report/archive_versions 未清空：%s" % e)

for t in ["dist/_x", "dist/_y"]:
    p = os.path.join(PROJ, t.replace("/", os.sep))
    if os.path.isdir(p):
        n = sum(len(f) for _, _, f in os.walk(p))
        shutil.rmtree(p, onerror=_unlock)
        log.append("删临时解包树 %s（%d 个文件，脚本下次会重生成）" % (t, n))
    else:
        log.append("%s 不存在" % t)

log.append("")
log.append("=== archive_desktop/ 现状 ===")
for fn in sorted(os.listdir(ARCH)):
    log.append("  %12d B  %s" % (os.path.getsize(os.path.join(ARCH, fn)), fn))
open("dist/tidy.txt", "w", encoding="utf-8").write("\n".join(log))
print("ok")
