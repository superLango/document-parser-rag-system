#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Full pipeline with 6-way concurrency across categories.

S3 (1 call) -> per category [S4 -> B1 -> B2 -> S6] concurrently -> merge records.
"""
import argparse
import concurrent.futures as cf
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(script, args, timeout=2400):
    p = subprocess.run([PY, os.path.join(ROOT, "scripts", script)] + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    if p.returncode != 0:
        print("FAIL", script, args[:2], (p.stderr or "")[-300:])
    return p.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    s3 = os.path.join(a.out, "s3.json")
    if not os.path.exists(s3):
        run("run_s3_one.py", ["--doc", a.doc, "--index", a.index,
                              "--base-url", a.base_url, "--model", a.model, "--out", s3])
    cats = [c.get("name") for c in ((json.load(open(s3, encoding="utf-8")).get("pred") or {})
                                    .get("categories") or []) if c.get("name")]
    print("categories:", cats)

    def one(cat):
        d = os.path.join(a.out, cat)
        os.makedirs(d, exist_ok=True)
        s4, b1, b2, s6 = (os.path.join(d, x) for x in ("s4.json", "b1.json", "b2.json", "s6.json"))
        run("run_s4_one.py", ["--doc", a.doc, "--index", a.index, "--category", cat,
                              "--s3", os.path.join(a.out, "s3.json"),
                              "--base-url", a.base_url, "--model", a.model, "--out", s4])
        common = os.path.join(d, "common.json")
        if cat == "热处理制度":
            # heat: B2-only route (no B1 table plan)
            run("run_s5_b2_one.py", ["--doc", a.doc, "--index", a.index, "--category", cat,
                                     "--s4", s4, "--common", common,
                                     "--fields", "材料牌号,试验方法,取样数量,取样位置,取样方向,取样说明,试验温度",
                                     "--base-url", a.base_url, "--model", a.model, "--out", b2])
            with open(b1, "w", encoding="utf-8") as f:
                f.write('{"plan": {"tables": []}}')
            with open(s6, "w", encoding="utf-8") as f:
                f.write('{"records": []}')
            return cat
        run("run_s5_b1_one.py", ["--doc", a.doc, "--index", a.index, "--category", cat,
                                 "--s4", s4, "--base-url", a.base_url, "--model", a.model, "--out", b1])
        b2_cmd = ["--doc", a.doc, "--index", a.index, "--category", cat,
                  "--b1", b1, "--s4", s4, "--common", common,
                  "--fields", "材料牌号,试验方法,取样数量,取样位置,取样方向,取样说明,试验温度",
                  "--base-url", a.base_url, "--model", a.model, "--out", b2]
        try:
            _plan = json.load(open(b1, encoding="utf-8")).get("plan") or {}
            if _plan.get("tables"):
                b2_cmd.append("--no-clause-records")
        except Exception:
            pass
        run("run_s5_b2_one.py", b2_cmd)
        run("run_s6_min.py", ["--doc", a.doc, "--index", a.index, "--category", cat,
                              "--plan", b1, "--out", s6])
        return cat

    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        list(ex.map(one, cats))

    records = []
    for cat in cats:
        d = os.path.join(a.out, cat)
        s6, b2 = os.path.join(d, "s6.json"), os.path.join(d, "b2.json")
        recs = json.load(open(s6, encoding="utf-8")).get("records") or [] if os.path.exists(s6) else []
        sup, clauses = [], []
        if os.path.exists(b2):
            pr = json.load(open(b2, encoding="utf-8")).get("pred") or {}
            sup, clauses = pr.get("supplements") or [], pr.get("clause_records") or []
        for r in recs:
            rr = {k: v for k, v in r.items() if not k.startswith("_")}
            for s in sup:
                for k, v in (s.get("fields") or {}).items():
                    if v and not rr.get(k):
                        rr[k] = v
            rr["类别"] = cat
            for k in ("材料牌号", "项目名称", "标准要求", "单位", "试验方法",
                      "试验温度", "取样数量", "取样位置", "取样方向", "取样说明",
                      "试样状态", "尺寸厚度", "锻件类型"):
                rr.setdefault(k, "")
            records.append(rr)
        for c in clauses:
            rr = {"类别": cat}
            for k in ("材料牌号", "项目名称", "标准要求", "单位", "试验方法",
                      "试验温度", "取样数量", "取样位置", "取样方向", "取样说明",
                      "试样状态", "尺寸厚度", "锻件类型"):
                rr[k] = c.get(k) or ""
            records.append(rr)
        for h in (pr.get("heat_records") or []):
            if cat != "热处理制度":
                continue
            rr = {k: (h.get(k) or "") for k in
                  ("材料牌号", "工序名称", "工艺名称", "项目大类", "保温温度", "保温时间",
                   "升温速率", "降温速率", "装炉温度", "出炉温度", "冷却介质", "介质温度")}
            _t = h.get("保温温度") or ""
            _tm = h.get("保温时间") or ""
            _c = h.get("冷却介质") or ""
            _req = " ".join(x for x in [_t, _tm, _c] if x)
            rr.update({"类别": cat, "项目名称": h.get("工序名称") or "",
                       "标准要求": _req, "单位": "°C",
                       "试验温度": _t, "取样说明": h.get("工艺名称") or ""})
            records.append(rr)

    cols = ["类别", "材料牌号", "项目名称", "标准要求", "单位", "试验方法",
            "试验温度", "取样数量", "取样位置", "取样方向", "取样说明"]
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for r in records:
        print("| " + " | ".join(str(r.get(c, ""))[:32] for c in cols) + " |")
    print("\nTOTAL", len(records))
    json.dump(records, open(os.path.join(a.out, "final_records.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
