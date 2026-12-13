#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run B1 model + S6 on the 12 extra diverse tables."""
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PROBE_BASE", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("PROBE_MODEL", "Qwen4-35B-A3B-NVFP4")
PROBES = os.path.join(ROOT, "eval", "reports", "more12.json")
OUTDIR = os.path.join(ROOT, "eval", "reports", "probe_more")
INDEX = os.path.join(OUTDIR, "index", "probe")

HINT2PACK = {
    "S1_record_transposed": ("P3_record", "化学成分"),
    "S3_item_rows_matrix": ("P2_item_rows", "化学成分"),
    "S4_side_by_side": ("P1_grade_wide", "化学成分"),
    "S9_key_value": ("P7_key_value", "化学成分"),
    "S15_multi_block": ("P5_multi_block", "化学成分"),
    "S8_nested_span": ("P2_item_rows", "化学成分"),
}
PACKS = {
    "P1_grade_wide": "[规则包 P1] 行=牌号，列=属性；每组数据列写 columns[col]，列头温度写 column_attrs(col,temperature)，材料列写 row_axis(grade)。",
    "P2_item_rows": "[规则包 P2] 行=项目，列=属性/条件；row_axis(col=项目列)，属性列逐列 columns，重复行用 item_groups。",
    "P3_record": "[规则包 P3] 单行/少量记录、列=项目；record_columns 必填，columns 写 name/unit/operator。",
    "P5_multi_block": "[规则包 P5] 多块堆叠：元素行/含量行成对；每个元素一列，取下一行值；不漏块。",
    "P7_key_value": "[规则包 P7] 两列键值；item_groups 每行一条（name=key, cols=[1]）。",
}


def guess_cat(cap, grid):
    t = (cap + " " + grid[:2000]).lower()
    for kw, cat in [("化学成分", "化学成分"), ("化学", "化学成分"),
                    ("拉伸", "室温拉伸"), ("冲击", "夏比冲击"),
                    ("布氏", "布氏硬度"), ("洛氏", "洛氏硬度"),
                    ("低倍", "低倍"), ("晶粒", "晶粒度"),
                    ("持久", "高温光滑持久"), ("蠕变", "蠕变"),
                    ("热处理", "热处理制度"), ("探伤", "探伤"),
                    ("显微", "显微组织"), ("高倍", "高倍组织")]:
        if kw in t:
            return cat
    return "化学成分"


def call(system, user):
    body = {"model": MODEL, "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": user}],
            "temperature": 0, "top_p": 0.8, "max_tokens": 12000}
    req = urllib.request.Request(BASE.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def parse_json(s):
    if not s:
        return None
    s = s.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-z]*\n?", "", s)
        s = s.rstrip("`").strip()
    i, j = s.find("{"), s.rfind("}")
    try:
        return json.loads(s[i:j + 1]) if i >= 0 and j > i else None
    except Exception:
        return None


def grid_to_ir(grid):
    rows = []
    for line in grid.splitlines()[1:]:
        cells = []
        for m in re.finditer(r"\[R(\d+)\|C(\d+)\]([^\[]*)", line):
            cells.append({"text": m.group(3).strip(), "row": int(m.group(1)),
                          "col": int(m.group(2)), "rowspan": 1, "colspan": 1, "anchor": True})
        if cells:
            rows.append(cells)
    n_rows = max((c["row"] for r in rows for c in r), default=-1) + 1
    n_cols = max((c["col"] for r in rows for c in r), default=-1) + 1
    return {"n_rows": n_rows, "n_cols": n_cols, "header_rows": 1, "rows": rows,
            "raw_html": "", "header_paths": []}


def main():
    os.makedirs(INDEX, exist_ok=True)
    os.makedirs(os.path.join(OUTDIR, "plans"), exist_ok=True)
    parts = []
    pre = os.path.join(ROOT, "_shared", "system_preamble.md")
    if os.path.exists(pre):
        parts.append(open(pre, encoding="utf-8").read())
    for f in ("prompt.md", "prompt_sections/header_map.md", "prompt_sections/decision_flow.md"):
        parts.append(open(os.path.join(ROOT, "s5_b1_tableplan", f), encoding="utf-8").read())
    system = "\n\n".join(parts)
    probes = json.load(open(PROBES, encoding="utf-8"))
    chunks, res = [], []
    for i, p in enumerate(probes):
        pack, _ = HINT2PACK.get(p["hint"], ("P3_record", "化学成分"))
        cat = guess_cat(p["caption"], p["grid"])
        tid = "TBL_%03d" % i
        payload = {"category": cat, "tables": [{"table_id": tid, "caption": p["caption"],
                                                "grid_text": p["grid"]}]}
        raw = call(system + "\n\n" + PACKS[pack], json.dumps(payload, ensure_ascii=False))
        plan = parse_json(raw)
        pf = os.path.join(OUTDIR, "plans", "%02d.json" % i)
        if plan:
            for t in plan.get("tables") or []:
                t["table_id"] = tid
            json.dump({"plan": plan}, open(pf, "w", encoding="utf-8"), ensure_ascii=False)
            chunks.append({"chunk_id": tid, "chunk_type": "table", "title": p["caption"],
                           "html": "", "table_ir": grid_to_ir(p["grid"])})
        res.append({"n": i, "idx": p["idx"], "hint": p["hint"], "pack": pack, "category": cat,
                    "caption": p["caption"], "rows": p["n_rows"], "cols": p["n_cols"],
                    "parsed": bool(plan), "plan_file": pf if plan else "", "grid": p["grid"]})
        print(i, p["hint"], pack, "parsed" if plan else "FAIL", flush=True)
    json.dump({"doc_id": "probe", "chunks": chunks}, open(os.path.join(INDEX, "structure_chunks.json"),
                                                          "w", encoding="utf-8"), ensure_ascii=False)
    for r in res:
        if not r["parsed"]:
            continue
        out = os.path.join(OUTDIR, "s6_%02d.json" % r["n"])
        cmd = [sys.executable, os.path.join(ROOT, "scripts", "run_s6_min.py"),
               "--doc", "probe", "--index", os.path.join(OUTDIR, "index"),
               "--category", r["category"], "--plan", r["plan_file"], "--out", out]
        subprocess.run(cmd, check=False, capture_output=True, timeout=120)
        r["s6_file"] = out
    json.dump(res, open(os.path.join(OUTDIR, "results.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
