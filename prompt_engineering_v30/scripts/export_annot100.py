#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export 100 stratified tables for MANUAL annotation (no labels written)."""
import json
import os
import random
import sys

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

SURVEY = os.path.expanduser("~/table_survey/structures_s2.jsonl")
ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.expanduser("~/table_survey/annot100.json")

random.seed(20261212)


def doc_path(sha):
    for tier in ("advanced", "flash"):
        base = os.path.join(ROOT, sha[:2], sha, tier)
        if not os.path.isdir(base):
            continue
        fs = sorted(f for f in os.listdir(base) if f.endswith(".json"))
        if fs:
            return os.path.join(base, fs[-1])
    return None


def get_html(path, page, h):
    import hashlib
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return None, ""
    for p in d.get("pages") or []:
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


def compact(ir, cap):
    lines = render_table_grid(ir, "T", cap, max_rows=8, max_cell_chars=30).splitlines()
    out = []
    for ln in lines[:9]:
        out.append(ln[:220])
    return "\n".join(out)


def main():
    rows = [json.loads(l) for l in open(SURVEY, encoding="utf-8")]
    rows = [r for r in rows if r["n_rows"] >= 2 and r["n_cols"] >= 2]
    by = {}
    for r in rows:
        by.setdefault(r["structure"], []).append(r)
    total = sum(len(v) for v in by.values())
    picked, seen_hash = [], set()
    for st, lst in sorted(by.items()):
        random.shuffle(lst)
        quota = max(1, round(100 * len(lst) / total))
        n = 0
        for r in lst:
            if n >= quota:
                break
            if r["hash"] in seen_hash:
                continue
            p = doc_path(r["sha"])
            if not p:
                continue
            html, cap = get_html(p, r["page"], r["hash"])
            if not html:
                continue
            try:
                ir = table_ir_from_html(html)
            except Exception:
                continue
            if not ir:
                continue
            seen_hash.add(r["hash"])
            picked.append({
                "idx": len(picked),
                "sha": r["sha"][:12], "page": r["page"],
                "caption": cap[:50],
                "n_rows": ir.get("n_rows"), "n_cols": ir.get("n_cols"),
                "header_rows": int(ir.get("header_rows") or 0),
                "hint": st,
                "grid": compact(ir, cap),
            })
            n += 1
    picked = picked[:100]
    for i, p in enumerate(picked):
        p["idx"] = i
    json.dump(picked, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("exported", len(picked))
    from collections import Counter
    print(Counter(p["hint"] for p in picked))


if __name__ == "__main__":
    main()
