#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Batch-run S3 on N documents and aggregate recall / precision / unknown hit."""
import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)


def doc_size(index_dir, doc):
    p = os.path.join(index_dir, doc, "structure_chunks.json")
    o = json.load(open(p, encoding="utf-8"))
    return sum(len(str(c.get("text") or "")) + len(str(c.get("html") or "")) for c in o.get("chunks") or [])


def pick_docs(index_dir, n, exclude):
    docs = sorted(d for d in os.listdir(index_dir)
                  if os.path.isdir(os.path.join(index_dir, d)) and d not in exclude)
    sized = [(doc_size(index_dir, d), d) for d in docs]
    small = [d for s, d in sized if s < 8000]
    mid = [d for s, d in sized if 8000 <= s <= 30000]
    large = [d for s, d in sized if s > 30000]
    n_small = max(1, round(n * 0.4))
    n_mid = max(1, round(n * 0.4))
    n_large = max(1, n - n_small - n_mid)
    picked = small[:n_small] + mid[:n_mid] + large[:n_large]
    return picked[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--docs", default="")
    ap.add_argument("--index", default=os.path.join(REPO, "V2/data/b1_183_index"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "eval/reports/s3_batch"))
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    exclude = {"CB_NB_00101_L_LA-ST_12T_EN"}
    docs = a.docs.split(",") if a.docs else pick_docs(a.index, a.n, exclude)
    print("docs:", len(docs))

    rows = []
    t0 = time.time()
    for i, doc in enumerate(docs, 1):
        out = os.path.join(a.out_dir, doc.replace("/", "_") + ".json")
        cmd = [sys.executable, os.path.join(ROOT, "scripts", "run_s3_one.py"),
               "--doc", doc, "--out", out,
               "--base-url", a.base_url, "--model", a.model]
        t = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        dt = round(time.time() - t, 1)
        if not os.path.exists(out):
            print("[%d/%d] %s FAILED (%ss) %s" % (i, len(docs), doc[:40], dt, r.stderr[-200:]))
            continue
        o = json.load(open(out, encoding="utf-8"))
        m = o.get("metrics") or {}
        rows.append({"doc": doc, "elapsed_s": o.get("elapsed_s"), "call_s": o.get("call_s"),
                     "recall": m.get("recall"), "precision": m.get("precision"),
                     "unknown_hit": m.get("unknown_hit"), "missed": m.get("missed"),
                     "extra": m.get("extra_categories"), "gold": m.get("gold"),
                     "gold_not_in_vocab": m.get("gold_not_in_vocab"),
                     "pred_categories": m.get("pred_categories"),
                     "pred_unknown": m.get("pred_unknown"),
                     "validation": len(o.get("validation") or [])})
        print("[%d/%d] %s | recall %.2f | prec %.2f | unk %.2f | missed %s | extras %s | %ss" % (
            i, len(docs), doc[:32], m.get("recall") or 0, m.get("precision") or 0,
            m.get("unknown_hit") or 0, m.get("missed"), m.get("extra_categories"), o.get("elapsed_s")))

    if not rows:
        print("no results")
        return
    n_gold = sum(len(r["gold"] or []) for r in rows)
    n_hit = sum(len(set(r["gold"] or []) & (set(r["pred_categories"] or []) | set(r["pred_unknown"] or []))) for r in rows)
    n_pred = sum(len(r["pred_categories"] or []) for r in rows)
    n_pred_ok = sum(len(set(r["pred_categories"] or []) & set(r["gold"] or [])) for r in rows)
    unk_gold = sum(len(r["gold_not_in_vocab"] or []) for r in rows)
    unk_hit = sum(len(set(r["gold_not_in_vocab"] or []) & set(r["pred_unknown"] or [])) for r in rows)
    missed = [(r["doc"], c) for r in rows for c in (r["missed"] or [])]
    extras = [(r["doc"], c) for r in rows for c in (r["extra"] or [])]
    invalid = [(r["doc"], r["validation"]) for r in rows if r["validation"]]

    summary = {
        "docs": len(rows), "wall_min": round((time.time() - t0) / 60, 1),
        "gold_total": n_gold, "identified": n_hit, "recall": round(n_hit / max(1, n_gold), 3),
        "pred_total": n_pred, "pred_correct": n_pred_ok, "precision": round(n_pred_ok / max(1, n_pred), 3),
        "unknown_gold": unk_gold, "unknown_hit": unk_hit,
        "unknown_hit_rate": (round(unk_hit / unk_gold, 3) if unk_gold else None),
        "missed": missed, "extras": extras, "invalid": invalid,
        "per_doc": rows,
    }
    sp = os.path.join(a.out_dir, "summary.json")
    open(sp, "w", encoding="utf-8").write(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\n=== SUMMARY ===")
    print(json.dumps({k: summary[k] for k in ("docs", "wall_min", "gold_total", "identified", "recall",
                                              "pred_total", "precision", "unknown_gold", "unknown_hit",
                                              "unknown_hit_rate", "invalid")}, ensure_ascii=False, indent=2))
    print("missed:", len(missed))
    for d, c in missed:
        print("  MISS", d[:40], "|", c)
    print("extras:", len(extras))
    print("summary:", sp)


if __name__ == "__main__":
    main()
