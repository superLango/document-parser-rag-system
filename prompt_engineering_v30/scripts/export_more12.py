#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export 12 additional diverse tables (excluding annot100 hashes)."""
import json
import os
import sys

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

BASE = os.path.expanduser("~/table_survey")
ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
TARGETS = {"S8_nested_span": 3, "S3_item_rows_matrix": 2, "S1_record_transposed": 2,
           "S4_side_by_side": 2, "S9_key_value": 2, "S15_multi_block": 1}
OUT = os.path.join(BASE, "more12.json")


def doc_path(sha):
    for tier in ("advanced", "flash"):
        d = os.path.join(ROOT, sha[:2], sha, tier)
        if os.path.isdir(d):
            fs = sorted(f for f in os.listdir(d) if f.endswith(".json"))
            if fs:
                return os.path.join(d, fs[-1])
    return None


def table_html(path, page, h):
    import hashlib
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except Exception:
        return None, ""
    for p in doc.get("pages") or []:
        if p.get("page_idx") != page:
            continue
        for b in p.get("blocks") or []:
            if b.get("type") != "table":
                continue
            html, cap = "", ""
            for c in b.get("content") or []:
                if c.get("type") == "table_body":
                    html = c.get("content") or ""
                elif c.get("type") == "table_caption":
                    for x in c.get("content") or []:
                        if x.get("type") == "text":
                            cap += x.get("content") or ""
            if html and hashlib.md5(html.encode("utf-8", "ignore")).hexdigest()[:16] == h:
                return html, cap
    return None, ""


def main():
    ann = json.load(open(os.path.join(BASE, "annot100.json"), encoding="utf-8"))
    used = {(a["sha"], a["page"]) for a in ann}
    rows = [json.loads(l) for l in open(os.path.join(BASE, "structures_s2.jsonl"), encoding="utf-8")]
    picked = []
    for st, quota in TARGETS.items():
        n = 0
        for r in rows:
            if r["structure"] != st or (r["sha"][:12], r["page"]) in used:
                continue
            if r["n_rows"] < 2 or r["n_cols"] < 2:
                continue
            p = doc_path(r["sha"])
            if not p:
                continue
            html, cap = table_html(p, r["page"], r["hash"])
            if not html:
                continue
            ir = table_ir_from_html(html)
            if not ir:
                continue
            used.add((r["sha"][:12], r["page"]))
            grid = render_table_grid(ir, "T", cap, max_rows=8, max_cell_chars=30)
            picked.append({"idx": 100 + len(picked), "sha": r["sha"][:12], "page": r["page"],
                           "caption": cap[:50], "n_rows": ir.get("n_rows"),
                           "n_cols": ir.get("n_cols"),
                           "header_rows": int(ir.get("header_rows") or 0),
                           "hint": st, "grid": "\n".join(grid.splitlines()[:9])})
            n += 1
            if n >= quota:
                break
    json.dump(picked, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("exported", len(picked))


if __name__ == "__main__":
    main()
