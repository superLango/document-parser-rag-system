#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run B1 + S6 on the 30 labeled data tables."""
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PROBE_BASE", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("PROBE_MODEL", "Qwen4-35B-A3B-NVFP4")
OUT = os.path.join(ROOT, "eval", "reports", "data30_run")
INDEX = os.path.join(OUT, "index", "probe")
PACK = {"P1_grade_wide": "P1_grade_wide", "P2_item_rows": "P2_item_rows",
        "P3_record_transposed": "P3_record", "P5_multi_block": "P5_multi_block",
        "P7_key_value": "P7_key_value"}
PACKTXT = {
    "P1_grade_wide": "[规则包 P1] 行=牌号/材质，列=属性；每列 columns[col]；列头温度写 column_attrs；分组表头展开。",
    "P2_item_rows": "[规则包 P2] 行=项目，列=属性/条件；row_axis 项目列，属性列逐列 columns，item_groups 逐行。",
    "P3_record": "[规则包 P3] 单行/少量记录、列=项目；record_columns 必填，columns 写 name/unit/operator。",
    "P5_multi_block": "[规则包 P5] 多块堆叠：元素行/含量行成对，逐列取值，不漏块。",
    "P7_key_value": "[规则包 P7] 两列键值；item_groups 每行一条（name=key, cols=[1]）。",
}


def load_example(typ):
    p = os.path.join(ROOT, "s5_b1_tableplan", "examples_bank", typ + ".jsonl")
    if not os.path.exists(p):
        return ""
    for line in open(p, encoding="utf-8"):
        x = json.loads(line)
        return ("\n\n[同类型示例 grid]\n" + x["grid_text"][:3000] +
                "\n[同类型示例 plan]\n" + json.dumps(x["plan"], ensure_ascii=False)[:4000])
    return ""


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
        s = re.sub(r"^```[a-z]*\n?", "", s).rstrip("`").strip()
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
    return {"n_rows": max((c["row"] for r in rows for c in r), default=-1) + 1,
            "n_cols": max((c["col"] for r in rows for c in r), default=-1) + 1,
            "header_rows": 1, "rows": rows, "raw_html": "", "header_paths": []}


def main():
    grids = {}
    for f in ("data30.json", "data30b.json"):
        for x in json.load(open(os.path.join(ROOT, "eval", "reports", f), encoding="utf-8")):
            grids[x["idx"]] = x
    labels = []
    for f in ("data30_labels_part1.json", "data30_labels_part2.json",
              "data30_labels_part3.json", "data30b_labels.json"):
        labels += json.load(open(os.path.join(ROOT, "eval", "reports", f), encoding="utf-8"))["labels"]
    labels = [l for l in labels if l.get("role") == "data"]
    os.makedirs(INDEX, exist_ok=True)
    parts = []
    pre = os.path.join(ROOT, "_shared", "system_preamble.md")
    if os.path.exists(pre):
        parts.append(open(pre, encoding="utf-8").read())
    for f in ("prompt.md", "prompt_sections/header_map.md", "prompt_sections/decision_flow.md"):
        parts.append(open(os.path.join(ROOT, "s5_b1_tableplan", f), encoding="utf-8").read())
    system = "\n\n".join(parts)
    chunks, res = [], []
    for n, l in enumerate(labels):
        g = grids[l["idx"]]
        pack = PACK.get(l["type"], "P3_record")
        tid = "TBL_%03d" % n
        payload = {"category": l["category"], "tables": [{"table_id": tid,
                                                          "caption": g["caption"], "grid_text": g["grid"]}]}
        raw = call(system + "\n\n" + PACKTXT[pack] + load_example(pack), json.dumps(payload, ensure_ascii=False))
        plan = parse_json(raw)
        pf = os.path.join(OUT, "plans", "%02d.json" % n)
        os.makedirs(os.path.dirname(pf), exist_ok=True)
        if plan:
            for t in plan.get("tables") or []:
                t["table_id"] = tid
            json.dump({"plan": plan}, open(pf, "w", encoding="utf-8"), ensure_ascii=False)
            chunks.append({"chunk_id": tid, "chunk_type": "table", "title": g["caption"],
                           "html": "", "table_ir": grid_to_ir(g["grid"])})
        res.append({"n": n, "idx": l["idx"], "type": l["type"], "category": l["category"],
                    "caption": g["caption"], "parsed": bool(plan),
                    "plan_file": pf if plan else "", "grid": g["grid"]})
        print(n, l["idx"], l["category"], "parsed" if plan else "FAIL", flush=True)
    json.dump({"doc_id": "probe", "chunks": chunks}, open(os.path.join(INDEX, "structure_chunks.json"),
                                                          "w", encoding="utf-8"), ensure_ascii=False)
    for r in res:
        if not r["parsed"]:
            continue
        out = os.path.join(OUT, "s6_%02d.json" % r["n"])
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "run_s6_min.py"),
                        "--doc", "probe", "--index", os.path.join(OUT, "index"),
                        "--category", r["category"], "--plan", r["plan_file"], "--out", out],
                       capture_output=True, timeout=120)
        r["s6_file"] = out
    json.dump(res, open(os.path.join(OUT, "results.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
