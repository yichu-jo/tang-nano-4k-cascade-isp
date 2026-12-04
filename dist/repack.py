import subprocess, sys, os

RAR = r"C:\Program Files\WinRAR\Rar.exe"
DIST = r"D:\qoderproject\qiansai\dist"
ARCH = "code_b68.rar"
NAME = "README-\u63d0\u4ea4\u8bf4\u660e.md"


def run(args):
    r = subprocess.run([RAR] + args, cwd=DIST, capture_output=True)
    out = r.stdout.decode("gbk", "replace")
    return r.returncode, out


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "update":
        code, out = run(["a", "-ep1", ARCH, NAME])
        print("rc", code)
        print(out[-800:])
    elif action == "test":
        code, out = run(["t", ARCH])
        print("rc", code)
        print(out[-400:])
    elif action == "count":
        code, out = run(["vt", ARCH])
        paths = [l.split(":", 1)[1].strip() for l in out.splitlines()
                 if l.strip().startswith("\u540d\u79f0:")]
        print("entries", len(paths))
        print("readme", [p for p in paths if "README" in p])
    elif action == "extract":
        tmp = os.path.join(DIST, "_check")
        code, out = run(["x", "-y", "-ep1", ARCH, tmp + "\\" + NAME])
        print("rc", code)
        p = os.path.join(tmp, NAME)
        print("extracted", os.path.getsize(p))
        a = open(p, "rb").read()
        b = open(os.path.join(DIST, NAME), "rb").read()
        print("identical", a == b)
        print("has_new_title", "FPGA\u5b9e\u65f6\u56fe\u50cf\u9884\u5904\u7406\u52a0\u901f\u7cfb\u7edf".encode() in a)
        print("has_old_title", "\u57fa\u4e8e\u56fd\u4ea7".encode() in a)
        os.remove(p)
        os.rmdir(tmp)
