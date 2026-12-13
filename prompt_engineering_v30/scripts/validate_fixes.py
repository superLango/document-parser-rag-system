#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate N17/N17b/N18/N21/N22/N23/N24/N25 fixes on affected categories."""
import concurrent.futures as cf
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
C10 = os.path.join(ROOT, "corpus10", "out")


def find(prefix, root):
    hits = [d for d in glob.glob(os.path.join(root, prefix + "*")) if os.path.isdir(d)]
    return hits[0] if hits else None


def main():
    docs = {
        "gbt713": (find("GBT_713.7-2023", C10), "corpus10"),
        "nps": (find("NPS-TY4-SG038", C10), "corpus10"),
        "astm": (find("2502368", C10), "corpus10"),
        "sel029": (find("SEL_029", C10), "corpus10"),
    }
    idx = {"corpus10": os.path.join(ROOT, "corpus10", "index")}
    jobs = [
        ("gbt713", "夏比冲击"), ("gbt713", "弯曲"),
        ("nps", "低温冲击"), ("nps", "非金属夹杂"),
        ("astm", "布氏硬度"), ("astm", "高温拉伸"), ("astm", "夏比冲击"),
        ("sel029", "室温拉伸"), ("sel029", "晶间腐蚀"),
    ]
    out = os.path.join(ROOT, "corpus10", "fix_validation.jsonl")

    def job(item):
        key, cat = item
        base, ik = docs[key]
        if not base:
            return {"doc": key, "cat": cat, "error": "doc missing"}
        slug = os.path.basename(base)
        d = os.path.join(base, cat)
        t0 = time.time()
        r1 = subprocess.run([PY, os.path.join(ROOT, "scripts", "run_s5_b1_one.py"),
                             "--doc", slug, "--index", idx[ik], "--category", cat,
                             "--s4", os.path.join(d, "s4.json"),
                             "--base-url", "http://127.0.0.1:9989/v1",
                             "--model", "Qwen4-35B-A3B-NVFP4",
                             "--out", os.path.join(d, "b1.json")],
                            capture_output=True, text=True)
        r2 = subprocess.run([PY, os.path.join(ROOT, "scripts", "run_s6_min.py"),
                             "--doc", slug, "--index", idx[ik], "--category", cat,
                             "--plan", os.path.join(d, "b1.json"),
                             "--out", os.path.join(d, "s6.json")],
                            capture_output=True, text=True)
        n = 0
        try:
            n = json.load(open(os.path.join(d, "s6.json"), encoding="utf-8")).get("count", 0)
        except Exception:
            pass
        rec = {"doc": slug, "cat": cat, "b1_rc": r1.returncode, "s6_rc": r2.returncode,
               "n": n, "sec": round(time.time() - t0, 1)}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for rec in ex.map(job, jobs):
            print(rec, flush=True)


if __name__ == "__main__":
    main()
