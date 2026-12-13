#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render final S6 records as a grouped Markdown table."""
import collections
import json
import os
import sys

COLS = ["材料牌号", "项目名称", "标准要求", "单位", "试验方法", "试验温度",
        "取样数量", "取样位置", "取样方向", "取样说明"]


def trunc(v, n=36):
    s = str(v or "").replace("|", "/").replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


def main():
    src = sys.argv[1]
    dst = sys.argv[2]
    rows = json.load(open(src, encoding="utf-8"))
    groups = collections.OrderedDict()
    for r in rows:
        groups.setdefault(r.get("类别") or "未分类", []).append(r)

    out = ["# S6 记录（%s）" % os.path.basename(src), "",
           "总记录数：**%d**" % len(rows), ""]
    for cat, recs in groups.items():
        out.append("## %s（%d 条）" % (cat, len(recs)))
        out.append("")
        out.append("| # | " + " | ".join(COLS) + " |")
        out.append("|---:|" + "---|" * len(COLS))
        for i, r in enumerate(recs, 1):
            out.append("| %d | " % i + " | ".join(trunc(r.get(c)) for c in COLS) + " |")
        out.append("")
    open(dst, "w", encoding="utf-8").write("\n".join(out))
    print("wrote", dst, "records", len(rows), "groups", len(groups))


if __name__ == "__main__":
    main()
