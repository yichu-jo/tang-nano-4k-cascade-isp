# -*- coding: utf-8 -*-
"""从已解出的 _x 树重建代码包（条目路径干净、可逐条和旧包比对）。

    D:/python/python.exe dist/rebuild_pkg.py

对 _x 做的改动：删生成物与第三方报告、补 b68 报告、再从开发树刷新 README 与上位机脚本。
"""
import filecmp
import os
import shutil
import subprocess

RAR = r"C:\Program Files\WinRAR\Rar.exe"
DIST = r"D:\qoderproject\qiansai\dist"
ROOT = r"D:\qoderproject\qiansai"
X = os.path.join(DIST, "_x")
PNR = os.path.join(ROOT, "prj", "m3_live", "impl", "pnr")
NEW = os.path.join(DIST, "code_b68_new.rar")
NAME = "README-\u63d0\u4ea4\u8bf4\u660e.md"
REPORTS = ["m3_live.rpt.txt", "m3_live.log", "m3_live.timing_paths",
           "m3_live_tr_content.html"]
# 开发树里改过、必须同步进包的交付件：(源相对 ROOT, 包内相对 X)
SYNC = [(os.path.join("dist", NAME), NAME),
        (os.path.join("prj", "m3_live", "host", "uart_record.py"),
         os.path.join("prj", "m3_live", "host", "uart_record.py"))]

log = []

# ① 删生成物与第三方构建报告
pc = os.path.join(X, "prj", "m3_live", "host", "__pycache__")
if os.path.isdir(pc):
    shutil.rmtree(pc)
    log.append("removed %s" % pc)
xrep = os.path.join(X, "prj", "m3_camera", "src", "xmebius", "top.rpt.txt")
if os.path.exists(xrep):
    os.remove(xrep)
    log.append("removed %s" % xrep)

# ② 补 b68 报告
dst = os.path.join(X, "prj", "m3_live", "reports_b68")
os.makedirs(dst, exist_ok=True)
for f in REPORTS:
    shutil.copyfile(os.path.join(PNR, f), os.path.join(dst, f))
log.append("added reports_b68: %s" % ", ".join(REPORTS))

# ③ 从开发树刷新交付件本体
for src, rel in SYNC:
    sp, dp = os.path.join(ROOT, src), os.path.join(X, rel)
    shutil.copyfile(sp, dp)
    log.append("refreshed %-40s identical=%s" % (rel, filecmp.cmp(sp, dp, shallow=False)))

# ④ 重建
if os.path.exists(NEW):
    os.remove(NEW)
r = subprocess.run([RAR, "a", "-r", "-ep1", "-inul", NEW, "."], cwd=X, capture_output=True)
log.append("create rc=%d %s" % (r.returncode, r.stdout.decode("gbk", "replace")[-200:]))

r = subprocess.run([RAR, "vt", NEW], cwd=DIST, capture_output=True)
new_e = sorted(l.split(":", 1)[1].strip().lstrip("\\").replace("\\", "/")
               for l in r.stdout.decode("gbk", "replace").splitlines()
               if l.strip().startswith("\u540d\u79f0:") and not l.strip().endswith("\\"))

r = subprocess.run([RAR, "vt", os.path.join(DIST, "code_b68.rar")], cwd=DIST, capture_output=True)
old_e = sorted(l.split(":", 1)[1].strip().lstrip("\\").replace("\\", "/")
               for l in r.stdout.decode("gbk", "replace").splitlines()
               if l.strip().startswith("\u540d\u79f0:") and not l.strip().endswith("\\"))

log.append("")
log.append("旧包文件条目 %d，新包 %d" % (len(old_e), len(new_e)))
log.append("新增：")
for e in new_e:
    if e not in old_e:
        log.append("   + " + e)
log.append("删除：")
for e in old_e:
    if e not in new_e:
        log.append("   - " + e)
weird = [e for e in new_e if e.startswith("/") or "stage" in e or "__pycache__" in e]
log.append("异常条目（应为空）：%s" % weird)
log.append("新包大小 %d B" % os.path.getsize(NEW))

r = subprocess.run([RAR, "t", "-inul", NEW], cwd=DIST, capture_output=True)
log.append("rar t rc=%d" % r.returncode)

with open(os.path.join(DIST, "rebuild_log.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(log) + "\n")
print("done")
