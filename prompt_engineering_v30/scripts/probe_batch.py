#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Batch probe: B1 model -> plan -> real S6 -> records, for manual audit."""
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PROBE_BASE", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("PROBE_MODEL", "Qwen4-35B-A3B-NVFP4")
PROBES = os.path.join(ROOT, "eval", "reports", "annot100.json")
OUTDIR = os.path.join(ROOT, "eval", "reports", "probe_batch")
INDEX = os.path.join(OUTDIR, "index", "probe")

SELECT = [
    (7, "P1_grade_wide", "化学成分"), (22, "P1_grade_wide", "化学成分"),
    (27, "P1_grade_wide", "晶粒度"), (61, "P1_grade_wide", "化学成分"),
    (67, "P1_grade_wide", "室温拉伸"), (90, "P1_grade_wide", "化学成分"),
    (10, "P2_item_rows", "室温拉伸"), (23, "P2_item_rows", "室温拉伸"),
    (40, "P2_item_rows", "化学成分"), (60, "P2_item_rows", "高温拉伸"),
    (71, "P2_item_rows", "室温拉伸"), (92, "P2_item_rows", "室温拉伸"),
    (18, "P3_record", "化学成分"), (21, "P3_record", "化学成分"),
    (25, "P3_record", "低倍"), (51, "P3_record", "夏比冲击"),
    (84, "P3_record", "高温光滑持久"), (88, "P3_record", "室温拉伸"),
    (9, "P5_multi_block", "化学成分"), (16, "P5_multi_block", "化学成分"),
    (52, "P6_long_list", "化学成分"), (57, "P6_long_list", "化学成分"),
]

PACKS = {
    "P1_grade_wide": "[规则包 P1] 行=牌号，列=属性；所有数值列写 columns[col]（name/unit/operator），多行表头按路径展开，不丢列。",
    "P2_item_rows": "[规则包 P2] 行=项目，列=属性；row_axis 用项目列，属性列逐列写 columns（role=attr），item_groups 逐行给项目名与 cols。",
    "P3_record": "[规则包 P3] 单行/少量记录、列=项目；record_columns 必填，columns 给每列 name/unit/operator。",
    "P5_multi_block": "[规则包 P5] 多块堆叠：元素行/含量行成对出现；每个元素一列，值为下一行对应单元格；不要只看第一对。",
    "P6_long_list": "[规则包 P6] 长清单：行=条目，列=字段；用 item_groups 或 record_columns 输出，别丢行。",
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
            "temperature": 0, "top_p": 0.8, "max_tokens": 12000}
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


def grid_to_ir(grid, cap):
    rows = []
    for line in grid.splitlines()[1:]:
        cells = []
        for m in re.finditer(r"\[R(\d+)\|C(\d+)\]([^\[]*)", line):
            cells.append({"text": m.group(3).strip(), "row": int(m.group(1)),
                          "col": int(m.group(2)), "rowspan": 1, "colspan": 1,
                          "anchor": True})
        if cells:
            rows.append(cells)
    n_rows = (max(c["row"] for r in rows for c in r) + 1) if rows else 0
    n_cols = (max(c["col"] for r in rows for c in r) + 1) if rows else 0
    header_rows = 1
    return {"n_rows": n_rows, "n_cols": n_cols, "header_rows": header_rows,
            "rows": rows, "raw_html": "", "header_paths": []}


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    os.makedirs(INDEX, exist_ok=True)
    probes = {p["idx"]: p for p in json.load(open(PROBES, encoding="utf-8"))}
    system = load_prompt()
    chunks, results = [], []
    plans_dir = os.path.join(OUTDIR, "plans")
    os.makedirs(plans_dir, exist_ok=True)
    for n, (idx, pack, cat) in enumerate(SELECT):
        p = probes[idx]
        tid = "TBL_%03d" % n
        payload = {"category": cat, "tables": [{"table_id": tid,
                                                "caption": p["caption"],
                                                "grid_text": p["grid"]}]}
        raw = call(system + "\n\n" + PACKS[pack], json.dumps(payload, ensure_ascii=False))
        plan = parse_json(raw)
        rec_path = os.path.join(OUTDIR, "plans", "%02d_%s.json" % (n, pack))
        if plan:
            for t in plan.get("tables") or []:
                t["table_id"] = tid
            json.dump(plan, open(rec_path, "w", encoding="utf-8"), ensure_ascii=False)
            chunks.append({"chunk_id": tid, "chunk_type": "table",
                           "title": p["caption"], "html": "",
                           "table_ir": grid_to_ir(p["grid"], p["caption"])})
        results.append({"n": n, "idx": idx, "pack": pack, "category": cat,
                        "table_id": tid, "parsed": bool(plan),
                        "caption": p["caption"], "rows": p["n_rows"], "cols": p["n_cols"],
                        "plan_file": rec_path if plan else "", "grid": p["grid"]})
        print(n, idx, pack, "parsed" if plan else "FAIL", flush=True)
    json.dump({"doc_id": "probe", "chunks": chunks},
              open(os.path.join(INDEX, "structure_chunks.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    json.dump(results, open(os.path.join(OUTDIR, "results.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # run S6 for each plan
    py = sys.executable
    s6 = os.path.join(ROOT, "scripts", "run_s6_min.py")
    for r in results:
        if not r["parsed"]:
            continue
        out = os.path.join(OUTDIR, "s6_%02d_%s.json" % (r["n"], r["pack"]))
        cmd = [py, s6, "--doc", "probe", "--index", os.path.join(OUTDIR, "index"),
               "--category", r["category"], "--plan", os.path.join(OUTDIR, "plans", os.path.basename(r["plan_file"])),
               "--out", out]
        try:
            subprocess.run(cmd, check=False, capture_output=True, timeout=300)
            r["s6_file"] = out
        except Exception as e:
            r["s6_error"] = str(e)
    json.dump(results, open(os.path.join(OUTDIR, "results.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("done", len(results))


if __name__ == "__main__":
    main()
