#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apply label corrections + R39-R41 prompt rules."""
import io
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(ROOT, "eval", "reports")

p2 = os.path.join(EV, "data30_labels_part2.json")
d = json.load(open(p2, encoding="utf-8"))
for x in d["labels"]:
    if x["idx"] == 212:
        x["category"] = "室温拉伸"
        x["note"] = "规格+室温性能表；此前误标高温拉伸，模型拒绝正确"
json.dump(d, open(p2, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

p3 = os.path.join(EV, "data30_labels_part3.json")
d = json.load(open(p3, encoding="utf-8"))
for x in d["labels"]:
    if x["idx"] == 310:
        x["type"] = "P3_record_transposed"
        x["note"] = "单数据行、列头为厚度条件（T≤100mm/t>100mm），应按列作项目"
json.dump(d, open(p3, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

prompt = os.path.join(ROOT, "s5_b1_tableplan", "prompt.md")
s = io.open(prompt, encoding="utf-8").read()
add = """
R39 单数据行且列头是规格/条件（如 T≤100mm、t>100mm）时：列头即项目名，
    record_columns 取全部列，columns[col].name=列头原文，不得把多列写成同一个名字
R40 Grade/钢号/牌号列必须进 row_axis(role=grade)，不得当作项目名或数据列
R41 多块/重复表头：按列名去重，同一元素/项目只保留一列一组，禁止整段重复展开
"""
if "R39" not in s:
    s = s.rstrip() + "\n" + add
io.open(prompt, "w", encoding="utf-8", newline="\n").write(s)
print("done")
