#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild all corpus indexes (S2 fix) then rerun affected categories.

- step 1: build_structure_chunks for every manifest entry (overwrite index)
- step 2: for each category, pick up to N docs with a non-empty table plan
          and rerun B1 + S6 (6 concurrent jobs)
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def slugify(name, sha):
    s = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", os.path.splitext(name)[0]).strip("_")
    return (s or "doc")[:60] + "_" + sha[:8]


def run(cmd, log):
    t0 = time.time()
    p = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    return p.returncode, round(time.time() - t0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=os.path.join(ROOT, "corpus100"))
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--skip-index", action="store_true")
    a = ap.parse_args()
    corpus = os.path.abspath(a.corpus)
    out_root = os.path.join(corpus, "out")
    index_root = os.path.join(corpus, "index")
    manifest = json.load(open(os.path.join(corpus, "manifest.json"), encoding="utf-8"))

    log_path = os.path.join(out_root, "rerun_6c.log")
    prog_path = os.path.join(out_root, "rerun_6c_progress.jsonl")
    logf = open(log_path, "a", encoding="utf-8")

    # step 1: rebuild indexes
    if not a.skip_index:
        def idx_job(m):
            slug = slugify(m["filename"], m["sha256"])
            st = os.path.join(corpus, m["sha256"], "doc.structured.json")
            if not os.path.exists(st):
                return ("skip", slug)
            rc, sec = run([PY, os.path.join(ROOT, "s2_index", "build_structure_chunks.py"),
                           "--structured", st, "--out", os.path.join(index_root, slug),
                           "--doc-id", slug], logf)
            return ("ok" if rc == 0 else "fail", slug)

        t0 = time.time()
        with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
            res = list(ex.map(idx_job, manifest))
        ok = sum(1 for r in res if r[0] == "ok")
        print(json.dumps({"index_rebuilt": ok, "elapsed_s": round(time.time() - t0, 1)}),
              flush=True)

    # step 2: collect jobs
    jobs = []
    by_cat = {}
    for slug in sorted(os.listdir(out_root)):
        d = os.path.join(out_root, slug)
        if not os.path.isdir(d):
            continue
        for cat in os.listdir(d):
            cd = os.path.join(d, cat)
            b1 = os.path.join(cd, "b1.json")
            s4 = os.path.join(cd, "s4.json")
            s6 = os.path.join(cd, "s6.json")
            if not (os.path.exists(s4) and os.path.exists(b1)):
                continue
            try:
                plan = json.load(open(b1, encoding="utf-8")).get("plan") or {}
            except Exception:
                continue
            if not plan.get("tables"):
                continue
            try:
                n = json.load(open(s6, encoding="utf-8")).get("count", 0)
            except Exception:
                n = 0
            by_cat.setdefault(cat, []).append((n, slug))
    for cat, rows in by_cat.items():
        if cat == "热处理制度":
            continue
        rows.sort(reverse=True)
        for n, slug in rows[:a.limit]:
            jobs.append((slug, cat))

    def job(item):
        slug, cat = item
        d = os.path.join(out_root, slug, cat)
        rc1, s1 = run([PY, os.path.join(ROOT, "scripts", "run_s5_b1_one.py"),
                       "--doc", slug, "--index", index_root, "--category", cat,
                       "--s4", os.path.join(d, "s4.json"),
                       "--base-url", "http://127.0.0.1:9989/v1",
                       "--model", "Qwen4-35B-A3B-NVFP4",
                       "--out", os.path.join(d, "b1.json")], logf)
        rc2, s2 = run([PY, os.path.join(ROOT, "scripts", "run_s6_min.py"),
                       "--doc", slug, "--index", index_root, "--category", cat,
                       "--plan", os.path.join(d, "b1.json"),
                       "--out", os.path.join(d, "s6.json")], logf)
        count = 0
        try:
            count = json.load(open(os.path.join(d, "s6.json"), encoding="utf-8")).get("count", 0)
        except Exception:
            pass
        rec = {"slug": slug, "category": cat, "b1_rc": rc1, "s6_rc": rc2,
               "count": count, "sec": round(s1 + s2, 1),
               "status": "ok" if rc1 == 0 and rc2 == 0 else "fail"}
        with open(prog_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    t0 = time.time()
    done = 0
    with cf.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for rec in ex.map(job, jobs):
            done += 1
            print("[%d/%d] %s %s n=%s %.1fs" % (done, len(jobs), rec["status"],
                                                rec["category"], rec["count"], rec["sec"]),
                  flush=True)
    print(json.dumps({"jobs": len(jobs), "elapsed_s": round(time.time() - t0, 1)},
                     ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
