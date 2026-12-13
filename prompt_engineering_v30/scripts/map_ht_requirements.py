# -*- coding: utf-8 -*-
"""Map existing special requirements onto HT categories (overlay)."""
import io
import json
import os

import yaml

ROOT = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30"
RULES = os.path.join(ROOT, "s5_b1_tableplan", "config", "rules.yaml")
OV = os.path.join(ROOT, "s5_b1_tableplan", "config", "category_requirements.json")

rules = yaml.safe_load(io.open(RULES, encoding="utf-8")) or {}
base = rules.get("category_requirements") or {}
overlay = json.load(io.open(OV, encoding="utf-8")) if os.path.exists(OV) else {}

# source category -> target categories (copy + adjust take)
COPIES = {
    "化学成分": ["气体分析"],
    "室温拉伸": ["低温拉伸", "弹性模量", "泊松比", "压缩试验", "剪切强度"],
    "布氏硬度": ["维氏硬度"],
    "弯曲": ["压扁试验", "扩口试验"],
    "低倍": ["塔形"],
    "非金属夹杂": ["粉末检测"],
    "断裂韧性": ["裂纹扩展速率"],
    "晶间腐蚀": ["均匀腐蚀", "应力腐蚀"],
}
TAKE = {
    "气体分析": "气体元素列（O/N/H/C/S 等）",
    "低温拉伸": "低温拉伸性能列（Rp0.2/Rm/A/Z）",
    "弹性模量": "弹性模量(E) 列",
    "泊松比": "泊松比(μ) 列",
    "压缩试验": "压缩性能列（Rmc/压缩模量/变形量）",
    "剪切强度": "剪切性能列（τ/剪切力）",
    "维氏硬度": "HV 列",
    "压扁试验": "压扁/压扁率列",
    "扩口试验": "扩口/扩口率列",
    "塔形": "塔形试验/发纹列",
    "粉末检测": "粒度/密度/流动性列",
    "裂纹扩展速率": "da/dN 或裂纹扩展速率列",
    "均匀腐蚀": "腐蚀速率/腐蚀增重列",
    "应力腐蚀": "应力腐蚀结果列",
}

for src, targets in COPIES.items():
    src_rule = dict(base.get(src) or {})
    for t in targets:
        if t in base or t in overlay:
            continue
        r = dict(src_rule)
        r["take"] = TAKE.get(t) or r.get("take")
        r["source_rule"] = src
        overlay[t] = r

# categories without a suitable source: minimal rule
for t in ["晶间腐蚀", "铁素体", "热膨胀"]:
    if t in base or t in overlay:
        continue
    overlay[t] = {"take": {"晶间腐蚀": "晶间腐蚀结果/腐蚀速率列",
                           "铁素体": "铁素体含量列",
                           "热膨胀": "线膨胀系数列"}[t],
                  "need": ["表内项目名与列头一致", "单位/试验条件保留"]}

json.dump(overlay, io.open(OV, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("overlay categories", len(overlay))
