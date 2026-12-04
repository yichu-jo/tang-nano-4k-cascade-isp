# -*- coding: utf-8 -*-
"""交付前终检：把包解到 dist/_y，逐条断言，输出一页判定。

    D:/python/python.exe dist/verify_pkg.py [包名]   # 默认检交付件 code_b68.rar
"""
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET

RAR = r"C:\Program Files\WinRAR\Rar.exe"
DIST = r"D:\qoderproject\qiansai\dist"
NAME = "README-\u63d0\u4ea4\u8bf4\u660e.md"
ARC = os.path.join(DIST, sys.argv[1] if len(sys.argv) > 1 else "code_b68.rar")
Y = os.path.join(DIST, "_y")
FS_MD5 = "0335c8574ec80c709f822b34282bb11e"


def _unlock(a, p, e):
    os.chmod(p, stat.S_IWRITE)
    a(p)


if os.path.isdir(Y):
    shutil.rmtree(Y, onerror=_unlock)
subprocess.run([RAR, "x", "-y", "-inul", ARC, Y + "\\"], cwd=DIST, capture_output=True)

files = []
for dp, dn, fn in os.walk(Y):
    dn.sort()
    for f in sorted(fn):
        files.append(os.path.relpath(os.path.join(dp, f), Y).replace("\\", "/"))
files.sort()

R = []
R.append("新包 %s  %d B (%.2f MB，限 200 MB)   解出文件 %d 个"
         % (os.path.basename(ARC), os.path.getsize(ARC), os.path.getsize(ARC) / 1048576, len(files)))
R.append("")


def chk(ok, msg):
    R.append("%-5s %s" % ("PASS" if ok else "FAIL", msg))
    return ok


allp = True
BAN = {"impl/ 中间产物": r"(^|/)impl/", "Python 缓存": "__pycache__",
       "技术文档目录": r"(^|/)report/", "手机原图": r"(^|/)tmp_frames/",
       "演示视频": r"\.mp4$", "PDF": r"\.pdf$", "历史码流": r"b5[68]_|b6[67]_.*\.fs"}
for label, pat in BAN.items():
    hits = [f for f in files if re.search(pat, f)]
    allp &= chk(not hits, "不含 %s（命中 %d）%s" % (label, len(hits), hits[:2]))

# 编译清单完整性
for g in [f for f in files if f.endswith(".gprj")]:
    gp = os.path.join(Y, g.replace("/", os.sep))
    gdir = os.path.dirname(g)
    try:
        refs = [el.attrib["path"] for el in ET.parse(gp).iter("File") if "path" in el.attrib]
    except Exception as e:
        allp &= chk(False, "%s 解析失败 %s" % (g, e))
        continue
    miss = [os.path.normpath(os.path.join(gdir, r)).replace("\\", "/")
            for r in refs if os.path.normpath(os.path.join(gdir, r)).replace("\\", "/") not in files]
    allp &= chk(not miss, "%s 的 %d 条清单全部在包内（缺 %d）%s" % (g, len(refs), len(miss), miss[:3]))

# 关键件
need = ["README-提交说明.md", "prj/m3_live/m3_live.gprj", "prj/m3_live/m3_live.cst",
        "prj/m3_live/m3_live.sdc", "prj/m3_live/build.tcl",
        "prj/m3_live/fs_archive/m3_live_b68_sobelline.fs",
        "prj/m3_live/host/uart_curve.py", "prj/m3_live/host/uart_record.py",
        "prj/m3_camera/src/top_m3.v", "prj/m3_camera/src/proc/win3x3.v",
        "prj/m3_live/reports_b68/m3_live.rpt.txt",
        "prj/m3_live/reports_b68/m3_live_tr_content.html"]
for n in need:
    allp &= chk(n in files, "包内必备件 %s" % n)

# 码流 md5 与 README/文档口径一致
fsp = os.path.join(Y, "prj/m3_live/fs_archive/m3_live_b68_sobelline.fs")
md5 = hashlib.md5(open(fsp, "rb").read()).hexdigest() if os.path.exists(fsp) else "-"
allp &= chk(md5 == FS_MD5, "交付码流 md5 = %s（README 与文档写的都是它）" % md5)

# 报告里的数字与文档口径一致
rpt = open(os.path.join(Y, "prj/m3_live/reports_b68/m3_live.rpt.txt"), encoding="utf-8", errors="replace").read()
for kw in ["CLS                         | 2213/2304", "BSRAM                       | 10/10",
           "GW1NSR-LV4CQN48PC6/I5"]:
    allp &= chk(kw in rpt, "b68 报告含 %r" % kw[:34])
tr = re.sub(r"<[^>]+>", " ", open(os.path.join(Y, "prj/m3_live/reports_b68/m3_live_tr_content.html"),
                                  encoding="utf-8", errors="replace").read())
tr = re.sub(r"\s+", " ", tr)
allp &= chk("Setup Violated Endpoints 0" in tr and "Hold Violated Endpoints 0" in tr,
            "b68 时序报告：0 setup / 0 hold 违例")
allp &= chk("79.760(MHz)" in tr and "44.856(MHz)" in tr, "b68 时序报告：Fmax 79.760 / 44.856 MHz")

# README 与磁盘上的源件逐字节一致
rp = os.path.join(Y, NAME)
same = open(rp, "rb").read() == open(os.path.join(DIST, NAME), "rb").read()
allp &= chk(same, "包内 README 与 dist 源件逐字节一致")

# 上位机脚本与开发树一致（改注释/改逻辑后必须同步进包）
for rel in [os.path.join("prj", "m3_live", "host", "uart_record.py"),
            os.path.join("prj", "m3_live", "host", "uart_curve.py")]:
    a = open(os.path.join(Y, rel), "rb").read()
    b = open(os.path.join(DIST, "..", rel), "rb").read()
    allp &= chk(a == b, "包内 %s 与开发树逐字节一致" % rel.replace("\\", "/"))

# 匿名扫描（README 自己那句列举关键词的话除外）
pat = re.compile(r"大学|学院|学校|实验室|指导教师|指导老师")
# README 第 7 节要把这些词本身写出来，从该节标题起豁免；用行号会比成正则更稳。
readme_decl = 0
_rn = open(os.path.join(Y, NAME), encoding="utf-8", errors="replace").read().splitlines()
for _i, _l in enumerate(_rn, 1):
    if _l.startswith("## 7."):
        readme_decl = _i
        break
leak = []
for f in files:
    if os.path.splitext(f)[1] not in (".v", ".vh", ".cst", ".sdc", ".tcl", ".py", ".md", ".log",
                                      ".txt", ".csv", ".xml", ".ipc", ".mod", ".user", ".gprj", ".html"):
        continue
    s = open(os.path.join(Y, f.replace("/", os.sep)), encoding="utf-8", errors="replace").read()
    for m in pat.finditer(s):
        ln = s.count("\n", 0, m.start()) + 1
        if f == NAME and readme_decl and ln >= readme_decl:
            continue
        leak.append("%s:%d %s" % (f, ln, m.group(0)))
allp &= chk(not leak, "校名/导师字样 0（README 第 7 节声明自身除外，起始行 %d）%s"
             % (readme_decl, leak[:3]))
usr = [f for f in files if re.search(r"23151|C:\\+Users", open(
    os.path.join(Y, f.replace("/", os.sep)), "rb").read().decode("utf-8", "replace"))]
allp &= chk(not usr, "无本机用户名/家目录 %s" % usr[:3])

with open(os.path.join(DIST, "verify_log.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(R) + "\n")
print("ALL_PASS" if allp else "HAS_FAIL")
