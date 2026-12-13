#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S1/S2 entry: MinerU parse -> export structured -> build structure_chunks.

Real chain (aligned with V2/impl/pipeline/server.py):
  1) mineru parse <pdf> --tier advanced -p all -o <md>/<doc>.md
  2) export_structured.py --pdf <pdf> --out <md>/<doc>.structured.json --tier advanced
     (reads ~/.mineru/doclib/parsed/<sha>/<tier>/*.json, keeps table_body HTML)
  3) build_structure_chunks.py --structured <structured.json> --out <task> --doc-id <doc>
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("FAILED:", " ".join(cmd[:3]))
        print((p.stderr or p.stdout or "")[-1200:])
        sys.exit(p.returncode)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default="", help="PDF path (optional; if given, run mineru parse first)")
    ap.add_argument("--structured", default="", help="existing *.structured.json")
    ap.add_argument("--out", required=True, help="task output dir")
    ap.add_argument("--doc-id", default="")
    ap.add_argument("--tier", default="advanced")
    ap.add_argument("--mineru", default="mineru", help="mineru CLI path")
    ap.add_argument("--max-chars", type=int, default=5000)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    doc = a.doc_id or (os.path.splitext(os.path.basename(a.pdf))[0] if a.pdf else "")

    structured = a.structured
    if a.pdf:
        md = os.path.join(a.out, doc + ".md")
        run([a.mineru, "parse", a.pdf, "--tier", a.tier, "-p", "all",
             "--wait", "1800", "-o", md])
        structured = os.path.join(a.out, doc + ".structured.json")
        run([sys.executable, os.path.join(ROOT, "s1_parse", "export_structured.py"),
             "--pdf", a.pdf, "--out", structured, "--tier", a.tier])
    if not structured or not os.path.exists(structured):
        print("no structured.json given/produced")
        sys.exit(2)

    run([sys.executable, os.path.join(ROOT, "s2_index", "build_structure_chunks.py"),
         "--structured", structured, "--out", a.out, "--doc-id", doc,
         "--max-chars", str(a.max_chars)])

    path = os.path.join(a.out, "structure_chunks.json")
    data = json.load(open(path, encoding="utf-8"))
    chunks = data.get("chunks") or []
    tables = [c for c in chunks if c.get("chunk_type") == "table"]
    no_ir = [c["chunk_id"] for c in tables if not (c.get("table_ir") or {}).get("rows")]
    no_html = [c["chunk_id"] for c in tables if not c.get("html")]
    print(json.dumps({"structure_chunks": path, "chunks": len(chunks), "tables": len(tables),
                      "tables_without_ir": no_ir[:10], "tables_without_html": no_html[:10]},
                     ensure_ascii=False, indent=2))
    if no_ir or no_html:
        sys.exit(1)


if __name__ == "__main__":
    main()
