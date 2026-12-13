#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1 type-pack probe v2: model actually parses 12 variant tables (3 per type)."""
import json
import os
import re
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PROBE_BASE", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("PROBE_MODEL", "Qwen4-35B-A3B-NVFP4")
PROBES = os.path.join(ROOT, "eval", "reports", "annot100.json")

# idx -> (pack, category)
SELECT = {
    22: ("P1_grade_wide", "化学成分"),
    61: ("P1_grade_wide", "化学成分"),
    67: ("P1_grade_wide", "室温拉伸"),
    60: ("P2_item_rows", "高温拉伸"),
    88: ("P2_item_rows", "室温拉伸"),
    92: ("P2_item_rows", "室温拉伸"),
    18: ("P3_record", "化学成分"),
    21: ("P3_record", "化学成分"),
    25: ("P3_record", "低倍"),
    97: ("P7_key_value", "夏比冲击"),
}

PACKS = {
    "P1_grade_wide": """[规则包 P1] 行=牌号/钢号，列=属性。
- row_axis 用牌号列（role=grade）；每个数值列必须是 columns[col] 并写 name/unit/operator；
- 多行表头按路径展开（如“化学成分/ C”）；分组列不要丢；
- 只取本类别列；非本类别列写 unresolved。""",
    "P2_item_rows": """[规则包 P2] 行=项目，列=属性/条件。
- row_axis 用项目列（试验项目/检验项目），role=item；
- 属性列（温度/方向/状态/数量/方法/部位）逐列写 columns[col]，role=attr；
- item_groups 逐行给项目名与 cols；不要只写 row_axis。""",
    "P3_record": """[规则包 P3] 单数据行/少量记录，列=项目。
- record_columns 必填，取全部项目列；
- columns 给每列 name/unit/operator（表头有 ≤/≥/± 时写 operator）；
- 行轴 role=none；不是宽表时不要造 item_groups。""",
    "P7_key_value": """[规则包 P7] 两列键值/参数表。
- 第一列为 key，第二列为 value；
- 用 item_groups 每行一条（name=key，cols=[1]），或 record_columns=[1] + columns；
- 不要因为列少就拒绝；unit 取表头单位。""",
}


def load_prompt():
    parts = []
    pre = os.path.join(ROOT, "_shared", "system_preamble.md")
    if os.path.exists(pre):
        parts.append(open(pre, encoding="utf-8").read())
    for f in ("prompt.md", "prompt_sections/header_map.md", "prompt_sections/decision_flow.md"):
        p = os.path.join(ROOT, "s5_b1_tableplan", f)
        if os.path.exists(p):
            parts.append(open(p, encoding="utf-8").read())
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
    cells = {}
    for m in re.finditer(r"\[R(\d+)\|C(\d+)\]([^\[]*)", grid_text):
        cells[(int(m.group(1)), int(m.group(2)))] = m.group(3).strip()
    rows = sorted({r for r, _ in cells})
    body_rows = rows[header_rows:] if len(rows) > header_rows else rows[1:]
    val_cols = set()
    for c in range(n_cols):
        vals = [cells.get((r, c), "") for r in body_rows]
        vals = [v for v in vals if v]
        norm = [v.replace("\\leqslant", "≤").replace("\\geqslant", "≥").replace("\\pm", "±") for v in vals]
        if norm and sum(1 for v in norm if re.match(r"^[<>≤≥±]?\s*\d", v)) >= max(1, len(norm) * 0.5):
            val_cols.add(c)
    mapped = set()
    for t in plan.get("tables") or []:
        for b in t.get("blocks") or []:
            for c in b.get("columns") or []:
                mapped.add(int(c.get("col", -1)))
            for it in b.get("item_groups") or []:
                for c in it.get("cols") or []:
                    mapped.add(int(c))
    return (len(val_cols & mapped) / len(val_cols)) if val_cols else None, sorted(val_cols)


def main():
    probes = {p["idx"]: p for p in json.load(open(PROBES, encoding="utf-8"))}
    system = load_prompt()
    out = []
    for idx, (pack, cat) in SELECT.items():
        p = probes[idx]
        payload = {"category": cat,
                   "tables": [{"table_id": "TBL", "caption": p["caption"],
                               "grid_text": p["grid"]}]}
        raw = call(system + "\n\n" + PACKS[pack], json.dumps(payload, ensure_ascii=False))
        plan = parse_json(raw)
        cov = coverage(plan, p["grid"], p["n_cols"], p["header_rows"]) if plan else (None, [])
        out.append({"idx": idx, "pack": pack, "category": cat,
                    "rows": p["n_rows"], "cols": p["n_cols"],
                    "parsed": bool(plan), "coverage": cov[0],
                    "val_cols": cov[1], "plan": plan, "raw": raw[:800]})
        print(idx, pack, "parsed" if plan else "FAIL", cov[0], flush=True)
    json.dump(out, open(os.path.join(ROOT, "eval", "reports", "probe_v2_results.json"),
                        "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
