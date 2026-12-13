#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end 0Cr13 pipeline: S4 -> B1 -> B2 -> S6 merge -> 28gold-like records."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
PY = sys.executable
DOC = "0Cr13Ni8Mo2Al技术条件"
IDX = os.path.join(REPO, "V2", "data", "b1_183_index")
URL = "http://127.0.0.1:9989/v1"
MODEL = "Qwen4-35B-A3B-NVFP4"
OUT = os.path.join(ROOT, "eval", "reports", "pipeline_0cr13")
COMMON = os.path.join(ROOT, "eval", "reports", "s4_common_test", "common.json")
FIELDS = "材料牌号,试验方法,取样数量,取样位置,取样方向,取样说明,试验温度"

S4 = {"化学成分": os.path.join(ROOT, "eval", "reports", "s4_smoke3", "chem.json"),
      "室温拉伸": os.path.join(ROOT, "eval", "reports", "s4_smoke_roomtemp2.json")}
B1 = {"化学成分": os.path.join(ROOT, "eval", "reports", "b1_smoke3v3", "chem.json"),
      "室温拉伸": os.path.join(ROOT, "eval", "reports", "b1_smoke3v3", "tensile.json")}


def run(script, args):
    p = subprocess.run([PY, os.path.join(ROOT, "scripts", script)] + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("FAIL", script, args[:2], (p.stderr or "")[-400:])
    return p.returncode == 0


def ensure(cat):
    d = os.path.join(OUT, cat)
    os.makedirs(d, exist_ok=True)
    s4 = S4.get(cat) or os.path.join(d, "s4.json")
    b1 = B1.get(cat) or os.path.join(d, "b1.json")
    if not os.path.exists(s4):
        run("run_s4_one.py", ["--doc", DOC, "--category", cat, "--base-url", URL,
                              "--model", MODEL, "--out", s4])
    if not os.path.exists(b1):
        run("run_s5_b1_one.py", ["--doc", DOC, "--category", cat, "--index", IDX,
                                 "--s4", s4, "--base-url", URL, "--model", MODEL, "--out", b1])
    b2 = os.path.join(d, "b2.json")
    run("run_s5_b2_one.py", ["--doc", DOC, "--category", cat, "--index", IDX,
                             "--b1", b1, "--s4", s4, "--common", COMMON, "--fields", FIELDS,
                             "--base-url", URL, "--model", MODEL, "--out", b2])
    s6 = os.path.join(d, "s6.json")
    run("run_s6_min.py", ["--doc", DOC, "--category", cat, "--index", IDX,
                          "--plan", b1, "--out", s6])
    return b1, b2, s6


def main():
    cats = ["化学成分", "室温拉伸", "布氏硬度"]
    grade = "0Cr13Ni8Mo2Al"
    if os.path.exists(COMMON):
        try:
            co = json.load(open(COMMON, encoding="utf-8"))
            items = (co.get("grades") or {}).get("items") or []
            if items:
                grade = items[0].get("grade") or grade
        except Exception:
            pass
    all_records = []
    for cat in cats:
        b1, b2, s6 = ensure(cat)
        recs = []
        if os.path.exists(s6):
            recs = json.load(open(s6, encoding="utf-8")).get("records") or []
        sup, clauses = [], []
        if os.path.exists(b2):
            pr = json.load(open(b2, encoding="utf-8")).get("pred") or {}
            sup = pr.get("supplements") or []
            clauses = pr.get("clause_records") or []
        plan = json.load(open(b1, encoding="utf-8")).get("plan") or {} if os.path.exists(b1) else {}
        tid = ((plan.get("tables") or [{}])[0]).get("table_id") if plan.get("tables") else None
        for r in recs:
            rr = {k: v for k, v in r.items() if not k.startswith("_")}
            for s in sup:
                if s.get("table_id") and tid and s.get("table_id") != tid:
                    continue
                for k, v in (s.get("fields") or {}).items():
                    if v and not rr.get(k):
                        rr[k] = v
            rr["类别"] = cat
            for k in ("材料牌号", "项目名称", "标准要求", "单位", "试验方法",
                      "试验温度", "取样数量", "取样位置", "取样方向"):
                rr.setdefault(k, "")
            all_records.append(rr)
        for c in clauses:
            rr = {"类别": cat, "材料牌号": c.get("材料牌号") or grade,
                  "项目名称": c.get("项目名称") or "", "标准要求": c.get("标准要求") or "",
                  "单位": c.get("单位") or "",
                  "试验方法": c.get("试验方法") or "", "试验温度": c.get("试验温度") or "",
                  "取样数量": c.get("取样数量") or "", "取样位置": c.get("取样位置") or "",
                  "取样方向": c.get("取样方向") or "", "取样说明": c.get("取样说明") or ""}
            for s in sup:
                for k, v in (s.get("fields") or {}).items():
                    if v and not rr.get(k):
                        rr[k] = v
            all_records.append(rr)

    cols = ["类别", "材料牌号", "项目名称", "标准要求", "单位", "试验方法",
            "试验温度", "取样数量", "取样位置", "取样方向", "取样说明"]
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for r in all_records:
        print("| " + " | ".join(str(r.get(c, ""))[:36] for c in cols) + " |")
    print("\nTOTAL", len(all_records))
    json.dump(all_records, open(os.path.join(OUT, "final_records.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
