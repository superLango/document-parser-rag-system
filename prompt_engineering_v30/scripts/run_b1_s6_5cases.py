#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pick 5 complex annotated tables, run B1 then S6, collect records."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
BASE = os.path.join(REPO, "V2", "data", "b1_manual_253_v1", "docs")
OUT = os.path.join(ROOT, "eval", "reports", "b1_5cases")
PY = sys.executable
URL = "http://127.0.0.1:9989/v1"
MODEL = "Qwen4-35B-A3B-NVFP4"

CASES = [
    ("426_F4PS101H296A0_Rev.C_宁德二期项目6号机组蒸汽发生器蒸汽发生器_备_管板用18MND5锻件采购规程", "化学成分", "TBL_00044"),
    ("373-F4PS104H28BA0_采购规程", "化学成分", "TBL_00047"),
    ("2410041--采购规程_F4PS116H34AA0_Rev.A_蒸汽发生器给水接管_人孔座_水平支承连接板用18MND5锻件采购规程", "化学成分", "TBL_00040"),
    ("d067", "化学成分", "TBL_00017"),
    ("PKZZDG-2410041-01", "化学成分", "TBL_00031"),
]


def convert_s4(doc, cat, path):
    o = json.load(open(os.path.join(BASE, doc, "input", "s4_categories", cat + ".json"), encoding="utf-8"))
    hint = {"pred": {"evidence": [{"chunk_id": e.get("block_id")} for e in o.get("evidence") or []
                                 if str(e.get("block_id") or "").startswith("TBL_")]}}
    json.dump(hint, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return hint


def main():
    os.makedirs(OUT, exist_ok=True)
    summary = []
    for doc, cat, tid in CASES:
        tag = doc[:24].replace(" ", "_") + "_" + tid
        s4 = os.path.join(OUT, tag + ".s4.json")
        b1 = os.path.join(OUT, tag + ".b1.json")
        s6 = os.path.join(OUT, tag + ".s6.json")
        convert_s4(doc, cat, s4)
        for stale in (b1, s6):
            if os.path.exists(stale):
                os.remove(stale)
        r1 = subprocess.run([PY, os.path.join(ROOT, "scripts", "run_s5_b1_one.py"),
                             "--doc", os.path.join(doc, "input"), "--category", cat, "--index", BASE,
                             "--s4", s4, "--base-url", URL, "--model", MODEL, "--out", b1],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r1.returncode != 0 or not os.path.exists(b1):
            summary.append({"doc": doc, "cat": cat, "tid": tid,
                            "error": (r1.stderr or "")[-400:], "returncode": r1.returncode})
            continue
        r2 = subprocess.run([PY, os.path.join(ROOT, "scripts", "run_s6_min.py"),
                             "--doc", os.path.join(doc, "input"), "--category", cat, "--index", BASE,
                             "--plan", b1, "--out", s6],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        o1 = json.load(open(b1, encoding="utf-8"))
        if r2.returncode != 0 or not os.path.exists(s6):
            summary.append({"doc": doc, "cat": cat, "tid": tid, "plan_tables": [],
                            "error": (r2.stderr or "")[-400:]})
            continue
        o6 = json.load(open(s6, encoding="utf-8")) if os.path.exists(s6) else {"count": -1, "records": []}
        tables = (o1.get("plan") or {}).get("tables") or []
        summary.append({"doc": doc, "cat": cat, "target_table": tid,
                        "plan_tables": [t.get("table_id") for t in tables],
                        "blocks": sum(len(t.get("blocks") or []) for t in tables),
                        "items": sum(len(b.get("item_groups") or []) for t in tables for b in t.get("blocks") or []),
                        "validation": o1.get("validation"),
                        "s6_count": o6.get("count"), "records": o6.get("records", [])[:20],
                        "stderr": (r1.stderr[-200:] + r2.stderr[-200:])})
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    for s in summary:
        print("##", s["doc"][:36], "| target", s.get("target_table"), "| plan", s.get("plan_tables"),
              "| blocks", s.get("blocks"), "| items", s.get("items"), "| s6", s.get("s6_count"),
              "| val", s.get("validation"), "| err", (s.get("error") or "")[:120])
        for rec in (s.get("records") or [])[:5]:
            print("   ", {k: v for k, v in rec.items() if not k.startswith("_")})


if __name__ == "__main__":
    main()
