import os
import re
import shutil
import hashlib

PROJ = "D:/qoderproject/qiansai"
SRC_NEW = PROJ + "/report/技术文档_v1(1).pdf"
DST_DOC = PROJ + "/report/技术文档_v1.pdf"
SUB = PROJ + "/提交件/嵌赛技术文档-FPGA实时图像预处理加速系统.pdf"
ARCHIVE = PROJ + "/archive_desktop/技术文档_20261031_Word版_串口口径未补.pdf"
LIST = PROJ + "/提交件/清单.txt"
MULTI = PROJ + "/dist/multiset.txt"
VERIFY = PROJ + "/dist/verify_pdf.txt"

OLD_MD5 = "a3edd7cb93f9644ab74687d714a41859"


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gate():
    reasons = []
    m = open(MULTI, encoding="utf-8").read()
    if "旧版是否一个字都没丢 (missing为空): True" not in m:
        reasons.append("multiset 未证明零丢字")
    if "多出的字符是否等于新增句的字符集合: True" not in m:
        reasons.append("multiset 未证明增量等于新增句")
    v = open(VERIFY, encoding="utf-8").read()
    for need in ("PASS  新版页数=25", "PASS  新版字体对象全部内嵌", "PASS  字体族与基线一致", "PASS  13个图号齐备"):
        if need not in v:
            reasons.append("verify 缺 " + need)
    return reasons


log = []
reasons = gate()
if reasons:
    log.append("拒绝执行，判据未过：" + "；".join(reasons))
else:
    log.append("判据全部通过，开始换件。")
    new_md5_expect = md5(SRC_NEW)
    new_bytes = os.path.getsize(SRC_NEW)

    cur_sub_md5 = md5(SUB)
    if cur_sub_md5 != OLD_MD5:
        log.append("停止：提交件当前 md5=%s 与预期旧值 %s 不符" % (cur_sub_md5, OLD_MD5))
    else:
        # 1. 旧版留档（硬链接，不多占字节）
        if not os.path.exists(ARCHIVE):
            os.link(SUB, ARCHIVE)
            log.append("旧版留档 -> %s（nlink=%d）" % (ARCHIVE, os.stat(ARCHIVE).st_nlink))
        # 2. 仓库里的规范名换成新版
        os.remove(DST_DOC)
        shutil.move(SRC_NEW, DST_DOC)
        log.append("report/技术文档_v1.pdf 已替换：字节=%d md5=%s" % (os.path.getsize(DST_DOC), md5(DST_DOC)))
        # 3. 提交件重建硬链接
        os.remove(SUB)
        os.link(DST_DOC, SUB)
        st = os.stat(SUB)
        ok_link = (st.st_nlink == 2 and md5(SUB) == md5(DST_DOC) == new_md5_expect)
        log.append("提交件重建：nlink=%d md5=%s 一致=%s" % (st.st_nlink, md5(SUB), ok_link))
        # 4. 更新清单
        if ok_link:
            txt = open(LIST, encoding="utf-8").read()
            pat = re.compile(r"嵌赛技术文档-FPGA实时图像预处理加速系统\.pdf\s+[\d,]+ B\s+md5=" + OLD_MD5 + r"\s+链接数=\d")
            if not pat.search(txt):
                log.append("停止：清单里没找到旧的技术文档行")
            else:
                new_line = "嵌赛技术文档-FPGA实时图像预处理加速系统.pdf                                  %d B  md5=%s  链接数=2" % (
                    new_bytes, new_md5_expect)
                txt = pat.sub(new_line, txt)
                note = "\n技术文档 2026-11-03 换版：Word 版 -> WPS 版，正文唯一改动是 §2.2.3（8）补一条串口 split/freeze 上报口径说明（+83 汉字）；25 页不变、字体全内嵌、旧版零丢字；旧版留档 archive_desktop/。\n"
                if "技术文档 2026-11-03 换版" not in txt:
                    txt = txt.rstrip("\n") + "\n" + note
                open(LIST, "w", encoding="utf-8").write(txt)
                log.append("清单已更新：md5 %s -> %s，字节 2398860 -> %d" % (OLD_MD5, new_md5_expect, new_bytes))
        # 5. 清理临时对照件
        for tmp in (PROJ + "/report/_old.pdf", PROJ + "/report/_new.pdf"):
            if os.path.isfile(tmp):
                os.remove(tmp)
                log.append("删除临时件 " + tmp)

open(PROJ + "/dist/swap_pdf.txt", "w", encoding="utf-8").write("\n".join(log) + "\n")
print("done")
