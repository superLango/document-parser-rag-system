# -*- coding: utf-8 -*-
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


def find(prefix):
    hits = [d for d in glob.glob(os.path.join(C10, prefix + "*")) if os.path.isdir(d)]
    return hits[0] if hits else None


JOBS = [(find("GBT_713.7-2023"), "夏比冲击"),
        (find("GBT_713.7-2023"), "弯曲"),
        (find("SEL_029"), "室温拉伸")]


def run(cmd):
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def job(item):
    base, cat = item
    slug = os.path.basename(base)
    d = os.path.join(base, cat)
    idx = os.path.join(ROOT, "corpus10", "index")
    t0 = time.time()
    r1 = run([PY, os.path.join(ROOT, "scripts", "run_s5_b1_one.py"), "--doc", slug,
              "--index", idx, "--category", cat, "--s4", os.path.join(d, "s4.json"),
              "--base-url", "http://127.0.0.1:9989/v1", "--model", "Qwen4-35B-A3B-NVFP4",
              "--out", os.path.join(d, "b1.json")])
    r2 = run([PY, os.path.join(ROOT, "scripts", "run_s6_min.py"), "--doc", slug,
              "--index", idx, "--category", cat, "--plan", os.path.join(d, "b1.json"),
              "--out", os.path.join(d, "s6.json")])
    n = 0
    try:
        n = json.load(open(os.path.join(d, "s6.json"), encoding="utf-8")).get("count", 0)
    except Exception:
        pass
    return {"doc": slug, "cat": cat, "b1": r1, "s6": r2, "n": n,
            "sec": round(time.time() - t0, 1)}


with cf.ThreadPoolExecutor(max_workers=3) as ex:
    for rec in ex.map(job, JOBS):
        print(rec, flush=True)
