# -*- coding: utf-8 -*-
"""Remove S3/B2 hardcoded mappings: cues migration + method fallbacks config."""
import io
import json
import os

ROOT = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30"
CUES = os.path.join(ROOT, "s3_categories", "category_cues.json")
B2 = os.path.join(ROOT, "scripts", "run_s5_b2_one.py")
OVR = os.path.join(ROOT, "s5_b2_supplement", "config", "method_overrides.json")
B2P = os.path.join(ROOT, "s5_b2_supplement", "prompt.md")

# 1) cues migration
c = json.load(io.open(CUES, encoding="utf-8"))
heat = c.setdefault("热处理制度", {})
add = ["保温温度", "保温时间", "升温速率", "降温速率", "装炉温度", "出炉温度",
       "冷却介质", "介质温度", "工序名称", "工艺名称", "去应力退火",
       "quenched and tempered", "normalized", "solution treated and aged",
       "stress relieved", "traitement thermique"]
have = set(heat.get("cues") or [])
heat["cues"] = list(heat.get("cues") or []) + [x for x in add if x not in have]
json.dump(c, io.open(CUES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 2) method overrides data file
os.makedirs(os.path.dirname(OVR), exist_ok=True)
over = {
    "夏比冲击": {"冲击": "GB/T 229", "AK": "GB/T 229", "KU2": "GB/T 229"},
    "低温冲击": {"冲击": "GB/T 229", "AK": "GB/T 229", "KV2": "GB/T 229"},
    "断裂韧性": {"KIC": "GB/T 4161", "K_IC": "GB/T 4161"},
    "布氏硬度": {"硬度": "GB/T 231.1"},
    "洛氏硬度": {"硬度": "GB/T 230.1"},
}
json.dump(over, io.open(OVR, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 3) B2 runner: inject method_fallbacks
s = io.open(B2, encoding="utf-8").read()
old = '''               "method_clauses": method,'''
new = '''               "method_fallbacks": _method_fallbacks(a.category),
               "method_clauses": method,'''
assert old in s
s = s.replace(old, new, 1)
helper = '''def _method_fallbacks(category):
    try:
        p = os.path.join(ROOT, "s5_b2_supplement", "config", "method_overrides.json")
        d = json.load(open(p, encoding="utf-8"))
        return d.get(category) or {}
    except Exception:
        return {}


def main():'''
assert "def main():" in s
s = s.replace("def main():", helper, 1)
io.open(B2, "w", encoding="utf-8", newline="\n").write(s)

# 4) B2 prompt rewrite
p = io.open(B2P, encoding="utf-8").read()
old = '''R21 方法就近匹配（B2-METHOD-01）：试验方法必须来自“同项目/同列”的方法条款或 method 列；
    冲击 A_KU/冲击吸收功 → GB/T 229；断裂韧性 K_IC → GB/T 4161；硬度 → GB/T 231.1（文档引用时）；
    不得拿相邻项目（如 KIC）的方法填冲击'''
new = '''R21 方法就近匹配（B2-METHOD-01）：试验方法必须来自“同项目/同列”的方法条款或 method 列；
    优先用输入 method_vocab（本类别最新版本）；未命中时可用 method_fallbacks（按项目名匹配）；
    仍无 → 保留原文或不写，不得拿相邻项目的方法顶替'''
assert old in p
p = p.replace(old, new, 1)
p = p.replace('（如“布氏硬度试验方法按 GB/T231.1”）', '（方法条款给出的标准号）')
p = p.replace('（如布氏硬度→GB/T 231.1）', '（方法条款给出的标准号）')
io.open(B2P, "w", encoding="utf-8", newline="\n").write(p)
print("patched")
