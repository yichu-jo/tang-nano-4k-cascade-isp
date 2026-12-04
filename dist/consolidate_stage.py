# -*- coding: utf-8 -*-
"""把散在 C 盘的项目件收进 D:/qoderproject/qiansai。

第一步（本脚本）：只建不删。
  1) 先判定 Desktop 上 3 个哈希命名文件与 实验视频.zip 是否属于本项目（按字节数+md5 反查 D 盘）
  2) 建 提交件/，六件用硬链接指向仓库里的原件（不产生第二份字节）
  3) 承诺书 pdf/扫描 jpg 从 Desktop 移入（D 盘原本没有，是唯一原件）
  4) 早期脚手架 tangnano4k_image_preproc 移入 archive_c/ 并加说明
  5) WPS 缓存里两份 D 盘没有的旧版技术文档 复制进 report/archive_versions/（缓存不动）
  6) 写 提交件/清单.txt：每项 = 绝对路径 + 字节数 + md5 + 对应表单格子
删除动作在 consolidate_clean.py 里，且只删 md5 已确认与 D 盘原件一致的文件。
"""
import os, shutil, hashlib, glob, json

PROJ = "D:/qoderproject/qiansai"
DESK = "C:/Users/23151/Desktop"
OUT = os.path.join(PROJ, "提交件")
WPS = "C:/Users/23151/Documents/WPS Cloud Files/.1170800407/cachedata"
log = []


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


# ---------- D 盘索引（按字节数） ----------
d_index = {}
for dp, dns, fns in os.walk(PROJ):
    dns[:] = [d for d in dns if d not in {"__pycache__", ".git"}]
    for fn in fns:
        p = os.path.join(dp, fn)
        try:
            d_index.setdefault(os.path.getsize(p), []).append(p)
        except OSError:
            pass

log.append("=== 1) Desktop 归属不明的文件 ===")
for n in ["34fbe7c958e2afdc611ca68f07104ce9.docx", "bf4c15aa87eec58270e26a5970114822.pdf",
          "d863a974-2595-4db2-a43b-709e64cc392e.pdf", "实验视频.zip", "~$赛题.docx"]:
    p = os.path.join(DESK, n)
    if not os.path.isfile(p):
        log.append("  %-46s 不存在" % n)
        continue
    s = os.path.getsize(p)
    hits = [q for q in d_index.get(s, []) if md5(q) == md5(p)]
    log.append("  %-46s %10d B  D 盘同内容：%s" % (n, s, "; ".join(hits) or "无"))

# ---------- 2) 提交件/ 硬链接 ----------
LINKS = [
    ("report/技术文档_v1.pdf", "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf"),
    ("dist/code_b68.rar", "嵌赛代码-FPGA实时图像预处理加速系统.rar"),
    ("video/out/演示视频_草稿v5.mp4", "嵌赛演示视频-FPGA实时图像预处理加速系统.mp4"),
    ("report/poster/作品海报_FPGA实时图像预处理加速系统.pdf", "嵌赛作品海报-FPGA实时图像预处理加速系统.pdf"),
    ("report/poster/作品海报_FPGA实时图像预处理加速系统.jpg", "嵌赛作品海报-FPGA实时图像预处理加速系统.jpg"),
    ("report/poster/作品海报_A3后备版.pdf", "嵌赛作品海报-A3后备版.pdf"),
]
PHOTOS = [
    ("report/figs/fig2_3_overall.jpg", "作品全貌图.jpg"),
    ("report/figs/fig3_1_camera.jpg", "开发板照片1-正面带摄像头.jpg"),
    ("report/figs/fig3_2_back.jpg", "开发板照片2-背面标签.jpg"),
    ("report/work/143.jpg", "开发板照片3-裸板排针面.jpg"),
    ("report/work/144.jpg", "开发板照片4-裸板底面.jpg"),
]

log.append("")
log.append("=== 2) 建 提交件/ 硬链接 ===")
os.makedirs(os.path.join(OUT, "报名照片"), exist_ok=True)
manifest = []


def hardlink(rel_src, name, subdir="", field=""):
    src = os.path.join(PROJ, rel_src.replace("/", os.sep))
    dst = os.path.join(OUT, subdir, name) if subdir else os.path.join(OUT, name)
    assert os.path.isfile(src), "源不存在：" + src
    if os.path.exists(dst):
        os.remove(dst)
    os.link(src, dst)
    same = os.path.getsize(dst) == os.path.getsize(src) and md5(dst) == md5(src)
    man = dict(name=os.path.relpath(dst, PROJ).replace("\\", "/"), real=rel_src,
               size=os.path.getsize(dst), md5=md5(dst), field=field, same=same)
    manifest.append(man)
    log.append("  %-52s -> %-46s %s" % (man["name"], rel_src, "OK" if same else "不一致!"))


hardlink(LINKS[0][0], LINKS[0][1], field="报名表单·技术文档（PDF ≤50M）")
hardlink(LINKS[1][0], LINKS[1][1], field="报名表单·全部代码（RAR ≤200M）")
hardlink(LINKS[2][0], LINKS[2][1], field="报名表单·演示视频（MP4/AVC ≤3min ≤300M）")
hardlink(LINKS[3][0], LINKS[3][1], field="报名表单·作品海报（PDF 或 PPT ≤50M）")
hardlink(LINKS[4][0], LINKS[4][1], field="海报备用 jpg（不提交，预览用）")
hardlink(LINKS[5][0], LINKS[5][1], field="海报 A3 后备版（Word 打不开 A1 时用）")
for s, n in PHOTOS:
    f = "报名表单·作品全貌图（最多1张）" if n.startswith("作品全貌图") else "报名表单·开发板重要角度高清照片（最多4张）"
    hardlink(s, n, subdir="报名照片", field=f)

# ---------- 3) 承诺书：C 盘唯一原件，移入 ----------
log.append("")
log.append("=== 3) 承诺书从 Desktop 移入 ===")
for n, field in [("59054-参赛作品承诺及使用授权书.pdf", "报名表单·承诺及使用授权书（PDF ≤50M）"),
                 ("59054-参赛作品承诺及使用授权书.jpg", "承诺书扫描原件（留档，不提交）")]:
    src = os.path.join(DESK, n)
    dst = os.path.join(OUT, n)
    before = md5(src)
    shutil.move(src, dst)
    after = md5(dst)
    manifest.append(dict(name="提交件/" + n, real="（C 盘移入，D 盘唯一原件）",
                         size=os.path.getsize(dst), md5=after, field=field, same=before == after))
    log.append("  %-44s %s -> %s  %s" % (n, before[:8], after[:8], "OK" if before == after else "不一致!"))

# ---------- 4) 早期脚手架移入 archive_c ----------
log.append("")
log.append("=== 4) 早期脚手架 ===")
SRC = "C:/Users/23151/Documents/deepseek-harness/default-workspace/tangnano4k_image_preproc"
DST = os.path.join(PROJ, "archive_c", "tangnano4k_image_preproc")
if os.path.isdir(SRC):
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.move(SRC, DST)
    files = [os.path.relpath(os.path.join(dp, f), DST).replace("\\", "/")
             for dp, _, fs in os.walk(DST) for f in fs]
    with open(os.path.join(PROJ, "archive_c", "README.md"), "w", encoding="utf-8") as f:
        f.write("# archive_c —— 从 C 盘收回的旧材料\n\n"
                "本目录内容**不属于提交件**，也不进代码包，只作留档。\n\n"
                "## tangnano4k_image_preproc/\n"
                "另一套早期的 OV5640 脚手架（来自 `C:\\Users\\23151\\Documents\\deepseek-harness\\default-workspace\\`），"
                "2026-10-31 收回。\n"
                "**未进提交包、未实机验证**；现役驱动在 `prj/m3_live/` 下，以那份为准。\n\n"
                "文件清单：\n\n" + "\n".join("- `%s`" % x for x in sorted(files)) + "\n\n"
                "## report/archive_versions 里的旧版技术文档\n"
                "改名前的旧作品名版本与早期版本，见 `../report/archive_versions/`。\n")
    log.append("  移入 %d 个文件：%s" % (len(files), DST))
else:
    log.append("  源目录不存在，跳过")

# ---------- 5) WPS 缓存里的旧版技术文档复制进 D ----------
log.append("")
log.append("=== 5) 旧版技术文档存档 ===")
ARCH = os.path.join(PROJ, "report", "archive_versions")
os.makedirs(ARCH, exist_ok=True)
want = {"嵌赛技术文档-基于国产SoC FPGA的实时图像预处理与自诊断系统.pdf": "旧作品名版",
        "技术文档_v1.pdf": "早期版_1.03MB"}
for dp, _, fns in os.walk(WPS):
    for fn in fns:
        if fn in want:
            src = os.path.join(dp, fn)
            s = os.path.getsize(src)
            if s in d_index and any(md5(q) == md5(src) for q in d_index[s]):
                log.append("  跳过（D 盘已有同内容）：%s" % fn)
                continue
            dst = os.path.join(ARCH, "%s__%s" % (want[fn], fn))
            shutil.copy2(src, dst)
            log.append("  复制 %s (%d B) -> %s" % (fn, s, os.path.relpath(dst, PROJ).replace("\\", "/")))

# ---------- 6) 清单 ----------
log.append("")
log.append("=== 6) 写清单 ===")
with open(os.path.join(OUT, "清单.txt"), "w", encoding="utf-8") as f:
    f.write("嵌赛 59054《FPGA实时图像预处理加速系统》提交件清单　生成 2026-10-31\n\n"
            "本目录里的六件海报/文档/代码/视频是**硬链接**，数据只有一份，真实位置见每行 real=。\n"
            "硬链接的风险：如果仓库里重新生成了同名文件（尤其 dist/code_b68.rar，改 README 就会变），\n"
            "本目录的链接可能指向旧内容 —— **上传前务必现算 md5 与下面比对**：\n"
            "    certutil -hashfile \"D:\\qoderproject\\qiansai\\提交件\\<文件名>\" MD5\n\n")
    for m in manifest:
        f.write("%-56s %12d B  md5=%s\n      格子：%s\n      真实：%s\n\n"
                % (m["name"], m["size"], m["md5"], m["field"], m["real"]))
open(os.path.join(PROJ, "dist", "consolidate_stage.txt"), "w", encoding="utf-8").write("\n".join(log))
json.dump(manifest, open(os.path.join(PROJ, "dist", "manifest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("staged，清单见 dist/consolidate_stage.txt")
