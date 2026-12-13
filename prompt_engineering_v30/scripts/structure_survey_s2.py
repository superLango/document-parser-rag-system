#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Structure survey on S2 output (table_ir + render), not raw MinerU HTML."""
import hashlib
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.join(os.path.expanduser("~"), "table_survey")
NUM_RE = re.compile(r"^[<>≤≥]?\s*\d+(?:\.\d+)?$")
GRADE_RE = re.compile(
    r"^(?:[A-Z]{1,4}\d|[0-9]?[A-Z]?Cr|H\d{3,4}|UNS\s?[A-Z]\d{5}|GH\d{4}|TC\d|TA\d|Q\d{3}|"
    r"\d{2}#|45#|20#|S\d{3}|A\d{3}|B\d{3}|C\d{3}|D\d{3}|E\d{3})", re.I)
META_KW = ["修订记录", "版本记录", "会签", "审批", "批准", "封面", "文件编号", "ncr",
           "更改记录", "修改记录", "编制", "校对", "标准化", "审核", "record of revision"]
TICK = {"√", "✓", "×", "✕", "○", "●", "△", "▲", "☆", "★"}


def rows_cells(ir):
    raw = ir.get("rows") or []
    if raw and isinstance(raw[0], list):
        return raw
    by_row = {}
    for c in ir.get("rows") or []:
        r = int(c.get("row", 0))
        by_row.setdefault(r, []).append(c)
    out = []
    for r in sorted(by_row):
        out.append(sorted(by_row[r], key=lambda c: int(c.get("col", 0))))
    return out


def first_col_values(rc, skip):
    vals = []
    for row in rc[skip:]:
        for c in row:
            if int(c.get("col", 0)) == 0:
                t = (c.get("text") or "").strip()
                if t:
                    vals.append(t)
                break
    return vals


def classify(ir, rc, caption):
    n_rows, n_cols = int(ir.get("n_rows") or 0), int(ir.get("n_cols") or 0)
    h = int(ir.get("header_rows") or 0)
    paths = ir.get("header_paths") or []
    cap = (caption or "").lower()
    flat = " ".join((c.get("text") or "") for row in rc[:4] for c in row).lower()
    allt = cap + " " + flat
    texts = [c.get("text") or "" for row in rc for c in row]
    nonempty = [t for t in texts if t]
    total = max(1, len(texts))

    if any(k in allt for k in META_KW):
        return "S10_meta"
    if nonempty and sum(1 for t in nonempty if t.strip() in TICK) >= max(3, len(nonempty) * 0.15):
        return "S11_checklist"
    if n_cols <= 3 and n_rows <= 2:
        return "S14_fragment"
    if len(nonempty) < total * 0.35 and ("公司" in flat or "技术条件" in flat):
        return "S10_meta"
    if "续" in (caption or "") and n_rows <= 8:
        return "S12_continuation"

    # multi_block: repeated (元素 row, 含量 row) pairs
    pairs = 0
    for i in range(len(rc) - 1):
        head = " ".join((c.get("text") or "") for c in rc[i])
        nxt = " ".join((c.get("text") or "") for c in rc[i + 1])
        if "元素" in head and "含量" in nxt:
            pairs += 1
    if pairs >= 2:
        return "S15_multi_block"

    if n_cols == 2 and n_rows <= 6:
        return "S9_key_value"
    if n_rows <= 3 and n_cols >= 5:
        return "S1_record_transposed"

    col0 = first_col_values(rc, h)
    row0 = rc[0] if rc else []
    nonnum0 = sum(1 for t in col0 if t and not NUM_RE.match(t))
    numrow0 = sum(1 for c in row0 if NUM_RE.match((c.get("text") or "").strip()))
    if col0 and nonnum0 >= max(1, len(col0) * 0.6) and numrow0 >= max(1, len(row0) * 0.3):
        return "S7_rotated_header"

    grades = sum(1 for t in col0 if GRADE_RE.match(t))
    if col0 and n_cols >= 3 and grades >= max(1, len(col0) * 0.4):
        return "S2_grade_wide"

    # grouped header: count top-level groups from header_paths
    groups = 0
    if paths:
        first = Counter(p[0] if isinstance(p, (list, tuple)) and p else str(p) for p in paths)
        groups = sum(1 for k, v in first.items() if v >= 2 and k)
    if groups >= 2:
        return "S4_side_by_side"

    body_spans = 0
    for row in rc[h:]:
        for c in row:
            try:
                if int(c.get("rowspan", 1)) > 1 or int(c.get("colspan", 1)) > 1:
                    body_spans += 1
            except Exception:
                pass
    if body_spans:
        return "S8_nested_span"
    if n_rows >= 12 and n_cols <= 6:
        return "S6_long_list"
    if h >= 2:
        return "S5_multi_header"
    if h == 1 and n_cols >= 6:
        return "S13_flat_wide"
    return "S3_item_rows_matrix"


def run(path, sha, tier):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return []
    out = []
    for p in d.get("pages") or []:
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
            ir = table_ir_from_html(html)
            if not ir:
                continue
            rc = rows_cells(ir)
            st = classify(ir, rc, cap)
            grid = render_table_grid(ir, "T", "", max_rows=8, max_cell_chars=0)
            out.append({
                "sha": sha, "tier": tier, "page": p.get("page_idx"),
                "caption": cap[:60], "structure": st,
                "n_rows": ir.get("n_rows"), "n_cols": ir.get("n_cols"),
                "header_rows": int(ir.get("header_rows") or 0),
                "header_paths": len(ir.get("header_paths") or []),
                "hash": hashlib.md5(html.encode("utf-8", "ignore")).hexdigest()[:16],
                "grid_head": grid.split("\n")[:3],
            })
    return out


def main():
    docs = {}
    for dp, _, fns in os.walk(ROOT):
        parts = dp.split(os.sep)
        if len(parts) < 3 or parts[-1] not in ("advanced", "flash"):
            continue
        sha, tier = parts[-2], parts[-1]
        for fn in fns:
            if fn.endswith(".json"):
                cur = docs.setdefault(sha, {})
                old = cur.get(tier)
                if old is None or fn > old[0]:
                    cur[tier] = (fn, os.path.join(dp, fn))
    rows = []
    for sha, tiers in sorted(docs.items()):
        tier = "advanced" if "advanced" in tiers else "flash"
        rows.extend(run(tiers[tier][1], sha, tier))
    with open(os.path.join(OUT, "structures_s2.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    c = Counter(r["structure"] for r in rows)
    print(json.dumps({"docs": len(docs), "tables": len(rows),
                      "by_structure": dict(c.most_common())}, ensure_ascii=False, indent=2))
    for st in c:
        ex = [r for r in rows if r["structure"] == st][:2]
        print("##", st)
        for r in ex:
            print("  ", r["n_rows"], "x", r["n_cols"], "h", r["header_rows"], "|",
                  r["caption"][:22], "|", r["grid_head"][:1])
    print("DONE")


if __name__ == "__main__":
    main()
