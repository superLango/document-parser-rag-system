#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Serial corpus runner: one document at a time, subprocess per stage.

- builds structure_chunks.json from staged structured JSON (S2)
- runs the full v30 pipeline per document with a fresh subprocess
- writes per-doc outputs and a progress.jsonl; skips docs already finished
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def slugify(name: str, sha: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", os.path.splitext(name)[0]).strip("_")
    return (s or "doc")[:60] + "_" + sha[:8]


def run(cmd, log_path, timeout=7200):
    t0 = time.time()
    with open(log_path, "a", encoding="utf-8") as log:
        log.write("\n$ " + " ".join(cmd) + "\n")
        log.flush()
        p = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
    return p.returncode, round(time.time() - t0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=os.path.join(ROOT, "corpus100"))
    ap.add_argument("--out", default="")
    ap.add_argument("--index", default="")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()

    corpus = os.path.abspath(a.corpus)
    out_root = os.path.abspath(a.out or os.path.join(corpus, "out"))
    index_root = os.path.abspath(a.index or os.path.join(corpus, "index"))
    os.makedirs(out_root, exist_ok=True)
    os.makedirs(index_root, exist_ok=True)
    manifest = json.load(open(os.path.join(corpus, "manifest.json"), encoding="utf-8"))
    if a.limit:
        manifest = manifest[:a.limit]
    progress_path = os.path.join(out_root, "progress.jsonl")
    done = set()
    if os.path.exists(progress_path):
        for line in open(progress_path, encoding="utf-8"):
            try:
                r = json.loads(line)
                if r.get("status") == "done":
                    done.add(r["slug"])
            except Exception:
                pass

    t_all = time.time()
    total_ok = total_fail = total_skip = 0
    for i, m in enumerate(manifest, 1):
        sha = m["sha256"]
        slug = slugify(m["filename"], sha)
        doc_out = os.path.join(out_root, slug)
        os.makedirs(doc_out, exist_ok=True)
        log_path = os.path.join(doc_out, "run.log")
        final = os.path.join(doc_out, "final_records.json")
        if slug in done and os.path.exists(final):
            total_skip += 1
            print("[%d/%d] SKIP %s" % (i, len(manifest), slug), flush=True)
            continue

        idx_doc = os.path.join(index_root, slug, "structure_chunks.json")
        structured = os.path.join(corpus, sha, "doc.structured.json")
        if not os.path.exists(idx_doc):
            rc, sec = run([PY, os.path.join(ROOT, "s2_index", "build_structure_chunks.py"),
                           "--structured", structured, "--out", os.path.join(index_root, slug),
                           "--doc-id", slug], log_path, timeout=600)
            if rc != 0:
                total_fail += 1
                with open(progress_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"slug": slug, "file": m["filename"], "status": "index_failed",
                                        "sec": sec}, ensure_ascii=False) + "\n")
                print("[%d/%d] INDEX_FAIL %s" % (i, len(manifest), slug), flush=True)
                continue

        t0 = time.time()
        rc, sec = run([PY, os.path.join(ROOT, "scripts", "run_full_pipeline_concurrent.py"),
                       "--doc", slug, "--index", index_root, "--out", doc_out,
                       "--workers", str(a.workers), "--base-url", a.base_url, "--model", a.model],
                      log_path, timeout=a.timeout)
        recs = 0
        if os.path.exists(final):
            try:
                recs = len(json.load(open(final, encoding="utf-8")))
            except Exception:
                recs = -1
        status = "done" if rc == 0 and recs > 0 else "failed"
        total_ok += status == "done"
        total_fail += status != "done"
        with open(progress_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"slug": slug, "file": m["filename"], "status": status,
                                "records": recs, "sec": sec}, ensure_ascii=False) + "\n")
        print("[%d/%d] %s %s recs=%s %.1fs" % (i, len(manifest), status.upper(), slug, recs, sec),
              flush=True)

    print(json.dumps({"documents": len(manifest), "ok": total_ok, "failed": total_fail,
                      "skipped": total_skip, "elapsed_s": round(time.time() - t_all, 1)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
