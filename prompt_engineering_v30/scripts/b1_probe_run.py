#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal B1 type-probe: run selected tables with type rule packs, measure column mapping coverage."""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PROBE_BASE", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("PROBE_MODEL", "Qwen4-35B-A3B-NVFP4")
PROBES = os.path.join(ROOT, "eval", "reports", "probe_tables.json")

# probe index -> (type pack, category)
SELECT = {
    2: ("P1_grade_conditions", "室温拉伸"),     # 材料牌号 + 热暴露条件 + 拉伸
    7: ("P4_side_by_side", "化学成分"),          # 元素|成分范围|偏差 ×2
    8: ("P4_side_by_side", "化学成分"),          # 元素|含量 ×2
    9: ("P2_item_rows", "力学性能"),             # 序号|试验项目|数量|方法|部位
    0: ("P3_record", "化学成分"),                # 类别|A|B|C|D
    1: ("P3_record", "化学成分"),                # 6|硬度|4|GB/T...
}

PACKS = {
    "P1_grade_conditions": """[规则包 P1] 行=牌号，列=属性/条件。
- row_axis 用牌号列，role=grade；
- 分组表头逐列展开：每个数据列写 columns[col].name（用表头路径拼接，如"热暴露条件/温度"）；
- 数值列必须写 value_operator（表头"不小于/≤/≥"）；
- condition_columns 写热暴露条件等非性能列；
- 不要丢任何数值列。""",
    "P4_side_by_side": """[规则包 P4] 双栏并列表：表头出现两组相同列名（如 元素|含量|元素|含量）。
- 把左右两栏当成同一逻辑表的 continuation：record_columns 取该表全部数据列；
- columns 逐列写 name（重复列名用左/右区分）；
- 不要只取左栏或右栏。""",
    "P2_item_rows": """[规则包 P2] 行=项目，列=属性。
- row_axis 用项目列（试验项目/检验项目），role=item；
- 属性列（数量/方法/部位）必须逐列写进 columns（role=attr，name=表头），不要只写 item_groups；
- item_groups 逐行给项目名与 cols；columns 里也要有对应列。""",
    "P3_record": """[规则包 P3] 单数据行、列=项目。
- record_columns 必填，取全部项目列；
- columns 给每列 name（表头文本）；
- 行轴 role=none，item_groups=[]。""",
}


def load_prompt():
    parts = []
    for f in ("prompt.md", "prompt_sections/header_map.md", "prompt_sections/decision_flow.md"):
        p = os.path.join(ROOT, "s5_b1_tableplan", f)
        if os.path.exists(p):
            parts.append(open(p, encoding="utf-8").read())
    pre = os.path.join(ROOT, "_shared", "system_preamble.md")
    if os.path.exists(pre):
        parts.insert(0, open(pre, encoding="utf-8").read())
    return "\n\n".join(parts)


def call(system, user):
    body = {"model": MODEL,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": 0, "top_p": 0.8, "max_tokens": 8000}
    req = urllib.request.Request(BASE.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"]


def parse_json(s):
    s = s.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-z]*\n?", "", s)
        s = s.rstrip("`").strip()
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(s[i:j + 1])
        except Exception:
            return None
    return None


def coverage(plan, grid_text, n_cols, header_rows=1):
    """Value columns = columns with >=50% numeric cells in data rows; mapped if referenced."""
    cells = {}
    for m in re.finditer(r"\[R(\d+)\|C(\d+)\]([^\[]*)", grid_text):
        cells[(int(m.group(1)), int(m.group(2)))] = m.group(3).strip()
    rows = sorted({r for r, _ in cells})
    body_rows = rows[header_rows:] if len(rows) > header_rows else rows[1:]
    val_cols = set()
    for c in range(n_cols):
        vals = [cells.get((r, c), "") for r in body_rows]
        vals = [v for v in vals if v]
        if vals and sum(1 for v in vals if re.match(r"^[<>≤≥]?\s*\d", v)) >= max(1, len(vals) * 0.5):
            val_cols.add(c)
    mapped = set()
    for t in plan.get("tables") or []:
        for b in t.get("blocks") or []:
            for c in b.get("columns") or []:
                if c.get("role") not in ("item",) or c.get("field") in ("value", "标准要求"):
                    mapped.add(int(c.get("col", -1)))
            for it in b.get("item_groups") or []:
                for c in it.get("cols") or []:
                    mapped.add(int(c))
    return (len(val_cols & mapped) / len(val_cols)) if val_cols else None, sorted(val_cols), sorted(mapped)


def main():
    probes = json.load(open(PROBES, encoding="utf-8"))
    system = load_prompt()
    out = []
    for idx, (pack, cat) in SELECT.items():
        p = probes[idx]
        sys_prompt = system + "\n\n" + PACKS[pack]
        payload = {"category": cat,
                   "tables": [{"table_id": "TBL", "caption": p["caption"],
                               "grid_text": p["grid_text"]}]}
        raw = call(sys_prompt, json.dumps(payload, ensure_ascii=False))
        plan = parse_json(raw)
        cov = None
        if plan:
            cov = coverage(plan, p["grid_text"], p["n_cols"], p.get("header_rows") or 1)
        out.append({"idx": idx, "pack": pack, "rows": p["n_rows"], "cols": p["n_cols"],
                    "caption": p["caption"][:30], "parsed": bool(plan),
                    "coverage": cov, "plan": plan, "raw": raw[:500]})
        print(idx, pack, "parsed" if plan else "FAIL", cov, flush=True)
    with open(os.path.join(ROOT, "eval", "reports", "probe_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
