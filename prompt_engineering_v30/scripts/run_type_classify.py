#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Global table-type classification for one document (S3-stage cache).

Classifies every table once (batches of 8) and writes
{table_id: {type, role, confidence, reason}} for B1 to reuse.

Usage:
  run_type_classify.py --doc D --index IDX --out table_types.json
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run_s5_b1_one import build_tables  # noqa: E402
from type_classify import classify_tables  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--category", default="", help="optional hint only")
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    doc = json.load(open(os.path.join(a.index, a.doc, "structure_chunks.json"), encoding="utf-8"))
    tables = build_tables(doc.get("chunks") or [])
    cls = classify_tables(a.base_url, a.model, a.category, tables) if tables else {}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(cls, f, ensure_ascii=False, indent=1)
    print(json.dumps({"tables": len(tables), "classified": len(cls)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
