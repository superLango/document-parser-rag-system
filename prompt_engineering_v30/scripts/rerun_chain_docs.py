#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Full per-category chain (S4 -> B1 -> S6 -> B2) for selected docs."""
import argparse
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
HEAT = "热处理制度"


def run(cmd, log):
    t0 = time.time()
    p = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    return p.returncode, round(time.time() - t0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", required=True, help="comma separated slugs")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit-cats", default="")
    a = ap.parse_args()
    out_root = os.path.join(ROOT, "corpus100", "out")
    idx_root = os.path.join(ROOT, "corpus100", "index")
    log = open(os.path.join(out_root, "rerun_chain.log"), "a", encoding="utf-8")
    prog = os.path.join(out_root, "rerun_chain_progress.jsonl")

    jobs = []
    only = set(x for x in a.limit_cats.split(",") if x)
    for slug in a.docs.split(","):
        d = os.path.join(out_root, slug)
        for cat in sorted(os.listdir(d)):
            cd = os.path.join(d, cat)
            if not os.path.isdir(cd):
                continue
            if only and cat not in only:
                continue
            jobs.append((slug, cat))

    def job(item):
        slug, cat = item
        d = os.path.join(out_root, slug, cat)
        base = ["--doc", slug, "--index", idx_root, "--category", cat,
                "--base-url", "http://127.0.0.1:9989/v1", "--model", "Qwen4-35B-A3B-NVFP4"]
        s4 = os.path.join(d, "s4.json")
        b1 = os.path.join(d, "b1.json")
        b2 = os.path.join(d, "b2.json")
        steps = []
        if not os.path.exists(s4):
            steps.append(("s4", [PY, os.path.join(ROOT, "scripts", "run_s4_one.py")] + base +
                          ["--s3", os.path.join(out_root, slug, "s3.json"), "--out", s4]))
        has_plan = False
        if cat != HEAT:
            steps.append(("b1", [PY, os.path.join(ROOT, "scripts", "run_s5_b1_one.py")] + base +
                          ["--s4", s4, "--out", b1]))
            steps.append(("s6", [PY, os.path.join(ROOT, "scripts", "run_s6_min.py"),
                                 "--doc", slug, "--index", idx_root, "--category", cat,
                                 "--plan", b1, "--out", os.path.join(d, "s6.json")]))
            if os.path.exists(b1):
                try:
                    has_plan = bool(json.load(open(b1, encoding="utf-8")).get("plan", {}).get("tables"))
                except Exception:
                    has_plan = False
        cmd_b2 = [PY, os.path.join(ROOT, "scripts", "run_s5_b2_one.py")] + base + [
            "--s4", s4, "--out", b2]
        if cat != HEAT:
            cmd_b2 += ["--b1", b1]
        if has_plan:
            cmd_b2.append("--no-clause-records")
        steps.append(("b2", cmd_b2))
        sec = 0.0
        rcs = []
        for name, cmd in steps:
            rc, s = run(cmd, log)
            rcs.append("%s:%s" % (name, rc))
            sec += s
            if rc != 0 and name in ("s4", "b1"):
                break
        rec = {"slug": slug, "category": cat, "rcs": rcs, "sec": round(sec, 1),
               "status": "ok" if all(not x.endswith(":1") for x in rcs) else "fail"}
        with open(prog, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, rec in enumerate(ex.map(job, jobs), 1):
            print("[%d/%d] %s %s %s %.1fs" % (i, len(jobs), rec["status"],
                                              rec["category"], rec["rcs"], rec["sec"]), flush=True)
    print(json.dumps({"jobs": len(jobs), "elapsed_s": round(time.time() - t0, 1)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
