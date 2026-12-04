# -*- coding: utf-8 -*-
"""对已交付的代码包做定向修补，不整目录重打包（免得重新决定排除范围）。

    D:/python/python.exe dist/patch_pkg.py

三步：删掉 README 承诺过不打包的生成物 → 补进 b68 的布局布线/时序原始报告 → 原地替换 README。
"""
import os
import shutil
import subprocess

RAR = r"C:\Program Files\WinRAR\Rar.exe"
DIST = r"D:\qoderproject\qiansai\dist"
ROOT = r"D:\qoderproject\qiansai"
ARCH = os.path.join(DIST, "code_b68.rar")
PREV = os.path.join(DIST, "code_b68_prev.rar")
STAGE = os.path.join(DIST, "stage")
NAME = "README-\u63d0\u4ea4\u8bf4\u660e.md"
PNR = os.path.join(ROOT, "prj", "m3_live", "impl", "pnr")

# 1) 备份当前交付件（就是刚才那份一模一样的副本，改名当回退点）
if not os.path.exists(PREV):
    shutil.copyfile(ARCH, PREV)

# 2) 删掉两处生成物 + 一份第三方构建报告（里面有别人机器上的 schoolwork 路径）
DELETE = [
    "prj\\m3_live\\host\\__pycache__\\uart_curve.cpython-314.pyc",
    "prj\\m3_live\\host\\__pycache__\\uart_record.cpython-314.pyc",
    "prj\\m3_camera\\src\\xmebius\\top.rpt.txt",
]

# 3) 补进 b68 的报告（文件名全 ASCII，避免中文参数坑）
REPORTS = ["m3_live.rpt.txt", "m3_live.log", "m3_live.timing_paths",
           "m3_live_tr_content.html"]

log = []


def run(args, tag):
    r = subprocess.run([RAR] + args, cwd=DIST, capture_output=True)
    out = r.stdout.decode("gbk", "replace")
    log.append("[%s] rc=%d %s" % (tag, r.returncode,
                                  " | ".join(l.strip() for l in out.splitlines()
                                             if l.strip())[-260:]))
    return r.returncode


for d in DELETE:
    run(["d", "-inul", ARCH, d], "del")

os.makedirs(STAGE, exist_ok=True)
for f in os.listdir(STAGE):
    os.remove(os.path.join(STAGE, f))
for f in REPORTS:
    shutil.copyfile(os.path.join(PNR, f), os.path.join(STAGE, f))
run(["a", "-inul", "-ap" + '"prj\\m3_live\\reports_b68"',
     ARCH] + [os.path.join("stage", f) for f in REPORTS], "add-reports")

shutil.copyfile(os.path.join(DIST, NAME), os.path.join(STAGE, NAME))
run(["a", "-inul", "-ep1", ARCH, NAME], "readme")
run(["t", "-inul", ARCH], "test")

out = subprocess.run([RAR, "vt", ARCH], cwd=DIST, capture_output=True)
txt = out.stdout.decode("gbk", "replace")
entries = [l.split(":", 1)[1].strip() for l in txt.splitlines()
           if l.strip().startswith("\u540d\u79f0:")]
log.append("entries=%d" % len(entries))
log.append("pycache=%d xmebius_rpt=%d reports=%s" % (
    sum("__pycache__" in e for e in entries),
    sum("xmebius" in e and "top.rpt" in e for e in entries),
    sorted(e for e in entries if "reports_b68" in e)))
log.append("size=%d md5_src=%s" % (os.path.getsize(ARCH), ""))

with open(os.path.join(DIST, "patch_log.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(log) + "\n")
print("done")
