#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export probe tables (post-S2 grid) for minimal B1 type experiment."""
import json
import os
import sys

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

SURVEY = os.path.expanduser("~/table_survey/structures_s2.jsonl")
ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.expanduser("~/table_survey/probe_tables.json")

TARGET = {
    "P1_grade_wide": "S2_grade_wide",
    "P3_record_transposed": "S1_record_transposed",
    "P4_side_by_side": "S4_side_by_side",
    "P2_item_rows_matrix": "S3_item_rows_matrix",
}
N = 3


def load_rows():
    rows = []
    for line in open(SURVEY, encoding="utf-8"):
        rows.append(json.loads(line))
    return rows


def doc_path(sha):
    for tier in ("advanced", "flash"):
        base = os.path.join(ROOT, sha[:2], sha, tier)
        if not os.path.isdir(base):
            continue
        fs = sorted(f for f in os.listdir(base) if f.endswith(".json"))
        if fs:
            return os.path.join(base, fs[-1])
    return None


def table_html(path, page, cap_hint="", html_hash=""):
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
            if not html:
                continue
            if html_hash:
                if hashlib.md5(html.encode("utf-8", "ignore")).hexdigest()[:16] == html_hash:
                    return html, cap
            elif not cap_hint or cap_hint[:10] in cap or cap[:10] in cap_hint:
                return html, cap
    return None, ""


def pick(rows, structure, n=N):
    cand = [r for r in rows if r["structure"] == structure]
    # diversify by size and sha
    cand.sort(key=lambda r: (r["sha"], r["n_rows"] * 100 + r["n_cols"]))
    out, seen = [], set()
    for r in cand:
        key = (r["sha"], r["n_rows"], r["n_cols"])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
        if len(out) >= n * 3:
            break
    picked, used = [], set()
    for r in out:
        if r["sha"] in used:
            continue
        used.add(r["sha"])
        picked.append(r)
        if len(picked) >= n:
            break
    return picked


def main():
    rows = load_rows()
    result = []
    for label, st in TARGET.items():
        for r in pick(rows, st):
            p = doc_path(r["sha"])
            if not p:
                continue
            html, cap = table_html(p, r["page"], r.get("caption") or "", r.get("hash") or "")
            if not html:
                continue
            ir = table_ir_from_html(html)
            if not ir:
                continue
            grid = render_table_grid(ir, "TBL", cap, max_rows=0, max_cell_chars=0)
            result.append({
                "probe_type": label,
                "sha": r["sha"], "page": r["page"], "caption": cap,
                "n_rows": ir.get("n_rows"), "n_cols": ir.get("n_cols"),
                "header_rows": int(ir.get("header_rows") or 0),
                "grid_text": grid,
            })
    json.dump(result, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("probes", len(result))
    for x in result:
        print(x["probe_type"], x["sha"][:8], x["n_rows"], "x", x["n_cols"], "|", x["caption"][:20])


if __name__ == "__main__":
    main()

