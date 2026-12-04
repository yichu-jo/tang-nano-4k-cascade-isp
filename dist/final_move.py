# -*- coding: utf-8 -*-
"""把承诺书的官方空白模板从 Desktop 收进 report/，并在提交件清单里记一笔。"""
import os, shutil, hashlib

DESK = "C:/Users/23151/Desktop"
PROJ = "D:/qoderproject/qiansai"
src = os.path.join(DESK, "d863a974-2595-4db2-a43b-709e64cc392e.pdf")
dst = os.path.join(PROJ, "report", "承诺书官方空白模板.pdf")


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


log = []
if os.path.isfile(src):
    before = md5(src)
    shutil.move(src, dst)
    log.append("移入 %s (%d B)  md5 %s -> %s  %s" % (os.path.basename(dst), os.path.getsize(dst),
                                                 before[:10], md5(dst)[:10],
                                                 "OK" if before == md5(dst) else "不一致!"))
else:
    log.append("源已不在（可能已移过）：%s" % src)

with open(os.path.join(PROJ, "提交件", "清单.txt"), "a", encoding="utf-8") as f:
    f.write("—— 附：不提交但相关的留档 ——\n"
            "承诺书官方空白模板：report/承诺书官方空白模板.pdf（原 Desktop 上哈希命名那份，2026-10-31 收回）\n"
            "早期脚手架留档：archive_c/tangnano4k_image_preproc/（未进提交包、未实机验证）\n"
            "旧版技术文档：report/archive_versions/（改名前旧作品名版 + 1.03 MB 早期版）\n"
            "报名照片的真实原件：report/figs/fig2_3_overall.jpg、fig3_1_camera.jpg、fig3_2_back.jpg、report/work/143.jpg、144.jpg\n")
log.append("清单.txt 已追加留档说明")

log.append("")
log.append("=== Desktop 剩余文件（应无本项目件）===")
for n in sorted(os.listdir(DESK)):
    p = os.path.join(DESK, n)
    log.append("  %s%s" % (n, "/" if os.path.isdir(p) else "  %d B" % os.path.getsize(p)))
open("dist/final_move.txt", "w", encoding="utf-8").write("\n".join(log))
print("done")
