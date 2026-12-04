import re
from collections import Counter
from pdfminer.high_level import extract_pages

PROJ = "D:/qoderproject/qiansai"
NEW = PROJ + "/report/技术文档_v1(1).pdf"
BASE = PROJ + "/提交件/嵌赛技术文档-FPGA实时图像预处理加速系统.pdf"
OUT = PROJ + "/dist/multiset.txt"

ADDED = ("·split、freeze两个比特是开关的原始状态，不叠加上面（7）说的5～9档显示门控："
         "所以日志里会出现非邻域档位下split=1而屏上标志格仍是深灰。"
         "上报的是\"按没按过\"，屏上画的是\"这档有没有东西可看\"，两者口径不同但不是数据打架。")


def joined(p):
    parts = []
    for elems in extract_pages(p):
        buf = []
        for e in elems:
            get = getattr(e, "get_text", None)
            if callable(get):
                buf.append(get())
        parts.append("".join(buf))
    return re.sub(r"\s+", "", "".join(parts))


a = joined(BASE)
b = joined(NEW)
ca, cb = Counter(a), Counter(b)
extra = cb - ca
missing = ca - cb
ref = Counter(re.sub(r"\s+", "", ADDED))

lines = []
lines.append("旧字数=%d 新字数=%d 净增=%d" % (len(a), len(b), len(b) - len(a)))
lines.append("新版多出的字符=%r (共%d)" % ("".join(sorted(extra.elements(), key=a.__contains__)), sum(extra.values())))
lines.append("旧版多出的字符=%r (共%d)" % ("".join(missing.elements()), sum(missing.values())))
lines.append("新增句归一化字数=%d" % len(re.sub(r"\s+", "", ADDED)))
lines.append("")
lines.append("多出的字符是否等于新增句的字符集合: %s" % (extra == ref))
lines.append("旧版是否一个字都没丢 (missing为空): %s" % (not missing))
if extra != ref:
    d1 = extra - ref
    d2 = ref - extra
    lines.append("  差集(多出但不在新增句)=%r" % "".join(d1.elements()))
    lines.append("  差集(新增句有但没多出)=%r" % "".join(d2.elements()))

open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("done")
