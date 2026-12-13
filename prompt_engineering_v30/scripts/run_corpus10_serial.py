#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Serial full-pipeline runner for corpus10 (documents serial, categories parallel)."""
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
CORPUS = os.path.join(ROOT, "corpus10")


def slugify(name, sha):
    s = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", os.path.splitext(name)[0]).strip("_")
    return (s or "doc")[:60] + "_" + sha[:8]


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    man = json.load(open(os.path.join(CORPUS, "manifest.json"), encoding="utf-8"))
    idx_root = os.path.join(CORPUS, "index")
    out_root = os.path.join(CORPUS, "out")
    os.makedirs(idx_root, exist_ok=True)
    os.makedirs(out_root, exist_ok=True)
    log_path = os.path.join(CORPUS, "serial.log")
    prog = os.path.join(CORPUS, "progress.jsonl")
    t_all = time.time()
    for i, m in enumerate(man, 1):
        slug = slugify(m["filename"], m["sha256"])
        t0 = time.time()
        with open(log_path, "a", encoding="utf-8") as log:
            st = os.path.join(CORPUS, m["sha256"], "doc.structured.json")
            subprocess.run([PY, os.path.join(ROOT, "s2_index", "build_structure_chunks.py"),
                            "--structured", st, "--out", os.path.join(idx_root, slug),
                            "--doc-id", slug], stdout=log, stderr=subprocess.STDOUT)
            rc = subprocess.run([PY, os.path.join(ROOT, "scripts", "run_full_pipeline_concurrent.py"),
                                 "--doc", slug, "--index", idx_root,
                                 "--out", os.path.join(out_root, slug),
                                 "--workers", str(workers)], stdout=log, stderr=subprocess.STDOUT).returncode
        final = os.path.join(out_root, slug, "final_records.json")
        n = 0
        if os.path.exists(final):
            try:
                n = len(json.load(open(final, encoding="utf-8")))
            except Exception:
                n = -1
        rec = {"idx": i, "slug": slug, "filename": m["filename"], "rc": rc, "records": n,
               "sec": round(time.time() - t0, 1)}
        with open(prog, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print("[%d/%d] %s rc=%s n=%s %.1fs" % (i, len(man), slug, rc, n, rec["sec"]), flush=True)
    print(json.dumps({"docs": len(man), "elapsed_s": round(time.time() - t_all, 1)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
