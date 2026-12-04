import io
import os
import re
import subprocess
import hashlib

DIST = "D:/qoderproject/qiansai/dist"
RAR = r"C:\Program Files\WinRAR\Rar.exe"
ARCH = DIST + "/code_b68.rar"
README = "README-\u63d0\u4ea4\u8bf4\u660e.md"
SUB = "D:/qoderproject/qiansai/\u63d0\u4ea4\u4ef6/\u5d4c\u8d5b\u4ee3\u7801-FPGA\u5b9e\u65f6\u56fe\u50cf\u9884\u5904\u7406\u52a0\u901f\u7cfb\u7edf.rar"
LIST = "D:/qoderproject/qiansai/\u63d0\u4ea4\u4ef6/\u6e05\u5355.txt"
OLD_MD5 = "7a4f93bf21911234da7496ca8acf8fb1"
LOG = DIST + "/readme_swap.txt"


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


log = []
src_md5 = md5(DIST + "/" + README)
log.append("README \u6e90\u4ef6 md5=%s size=%d" % (src_md5, os.path.getsize(DIST + "/" + README)))
log.append("\u66ff\u6362\u524d\u5f52\u6863 md5=%s size=%d nlink=%d" % (md5(ARCH), os.path.getsize(ARCH), os.stat(ARCH).st_nlink))

r = subprocess.run([RAR, "a", "-ep1", ARCH.replace("/", "\\"), README], cwd=DIST, capture_output=True)
out = r.stdout.decode("gbk", "replace") + "\n" + r.stderr.decode("gbk", "replace")
io.open(DIST + "/rar_a_out.txt", "w", encoding="utf-8").write("rc=%d\n%s" % (r.returncode, out))
log.append("rar a rc=%d ; \u8f93\u51fa\u91cc\u6709\u65e0 fail/critical/Corrupt: %s" % (
    r.returncode, bool(re.search(r"fail|critical|corrupt|\u9519\u8bef|\u5931\u8d25", out, re.I))))

new_md5 = md5(ARCH)
new_size = os.path.getsize(ARCH)
log.append("\u66ff\u6362\u540e\u5f52\u6863 md5=%s size=%d nlink=%d" % (new_md5, new_size, os.stat(ARCH).st_nlink))
if new_md5 == OLD_MD5:
    log.append("\u505c\u6b62\uff1a\u5f52\u6863 md5 \u6ca1\u53d8\uff0cREADME \u6ca1\u6253\u8fdb\u53bb")
else:
    v = subprocess.run(["D:/python/python.exe", "D:/qoderproject/qiansai/dist/verify_pkg.py"],
                       capture_output=True)
    vtxt = v.stdout.decode("utf-8", "replace") + "\n" + v.stderr.decode("utf-8", "replace")
    io.open(DIST + "/verify_pkg_out.txt", "w", encoding="utf-8").write(vtxt)
    passed = "ALL_PASS" in vtxt
    log.append("verify_pkg rc=%d ALL_PASS=%s" % (v.returncode, passed))
    if not passed:
        bad = [l for l in vtxt.split("\n") if "FAIL" in l or "ALL_FAIL" in l]
        log.append("FAIL \u884c\uff1a" + " | ".join(bad[:12]))
    else:
        # \u91cd\u5efa\u63d0\u4ea4\u4ef6\u786c\u94fe\u63a5\uff08rar a \u53ef\u80fd\u6362\u6389\u4e86 inode\uff0c\u94fe\u63a5\u4f1a\u6307\u5411\u65e7\u5185\u5bb9\uff09
        sub_md5_before = md5(SUB)
        log.append("\u63d0\u4ea4\u4ef6\u94fe\u63a5\u73b0\u5728 md5=%s size=%d nlink=%d\uff08\u662f\u5426\u5df2\u6307\u5411\u65e7\u5185\u5bb9: %s\uff09"
                   % (sub_md5_before, os.path.getsize(SUB), os.stat(SUB).st_nlink, sub_md5_before != new_md5))
        os.remove(SUB)
        os.link(ARCH, SUB)
        ok = os.stat(SUB).st_nlink == 2 and md5(SUB) == new_md5 == md5(ARCH)
        log.append("\u91cd\u5efa\u540e\uff1amd5=%s size=%d nlink=%d \u4e00\u81f4=%s"
                   % (md5(SUB), os.path.getsize(SUB), os.stat(SUB).st_nlink, ok))
        txt = io.open(LIST, encoding="utf-8").read()
        pat = re.compile(r"(\u5d4c\u8d5b\u4ee3\u7801-FPGA\u5b9e\u65f6\u56fe\u50cf\u9884\u5904\u7406\u52a0\u901f\u7cfb\u7edf\.rar\s+)[\d,]+ B\s+md5=" + OLD_MD5 + r"\s+\u94fe\u63a5\u6570=\d")
        if not pat.search(txt):
            log.append("\u505c\u6b62\uff1a\u6e05\u5355\u91cc\u6ca1\u627e\u5230\u65e7\u7684\u4ee3\u7801\u5305\u884c")
        else:
            txt = pat.sub(lambda m: m.group(1) + "%d B  md5=%s  \u94fe\u63a5\u6570=2" % (new_size, new_md5), txt)
            note = ("\n\u4ee3\u7801\u5305 2026-11-04 \u6362\u7248\uff1a\u53ea\u6539\u5305\u5185 README \u7b2c 1 \u8282\u4e24\u5904\u53e3\u5f84"
                    "\uff08\u7f3a `thr` \u5217\u7684\u662f 12 \u4efd\u91cc\u7684 8 \u4efd\uff0c\u4e0d\u662f 6 \u4efd\uff1b\u22651 s \u7a7a\u6d1e\u7a77\u4e3e\u4e3a "
                    "964 \u5904\uff0c\u5176\u4e2d 947 \u5904\u5728\u7206\u7a81\u65cf\u3001\u4fee\u597d\u540e\u7684 6 \u4efd\u91cc\u53ea\u6709 17 \u5904\uff0c"
                    "963 \u5904\u5e72\u51c0\uff0c\u552f\u4e00\u4f8b\u5916\u662f 200126 \u884c 8771\uff09\uff0c\u4e0e\u6280\u672f\u6587\u6863 \u00a7\u20092.2.3\uff088\uff09\u5bf9\u9f50\u3002"
                    "\u5176\u4f59\u6761\u76ee\u96f6\u589e\u5220\uff0cverify_pkg \u4ecd ALL_PASS\u3002\n")
            if "2026-11-04 \u6362\u7248" not in txt:
                txt = txt.rstrip("\n") + "\n" + note
            io.open(LIST, "w", encoding="utf-8").write(txt)
            log.append("\u6e05\u5355\u5df2\u66f4\u65b0\uff1amd5 %s -> %s\uff0c\u5b57\u8282 %d" % (OLD_MD5, new_md5, new_size))

io.open(LOG, "w", encoding="utf-8").write("\n".join(log) + "\n")
print("done")
