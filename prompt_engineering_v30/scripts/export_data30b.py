#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export 11 more acceptance-data tables (to reach 30)."""
import json
import os
import re
import sys

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

BASE = os.path.expanduser("~/table_survey")
ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.join(BASE, "data30b.json")
ACC = ["化学成分", "力学性能", "拉伸", "冲击", "硬度", "持久", "蠕变", "晶粒度",
       "非金属夹杂", "室温", "高温", "Rm", "Rp", "σb", "抗拉", "屈服"]
NUM = re.compile(r"^[<>≤≥±\\]?\s*(leqslant|geqslant|pm)?\s*\d")


def doc_path(sha):
    for tier in ("advanced", "flash"):
        d = os.path.join(ROOT, sha[:2], sha, tier)
        if os.path.isdir(d):
            fs = sorted(f for f in os.listdir(d) if f.endswith(".json"))
            if fs:
                return os.path.join(d, fs[-1])
    return None


def get_html(path, page, h):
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
    used = set()
    for f in ("data30.json", "annot100.json", "more12.json"):
        try:
            for x in json.load(open(os.path.join(BASE, f), encoding="utf-8")):
                used.add((x["sha"], x["page"]))
        except Exception:
            pass
    rows = [json.loads(l) for l in open(os.path.join(BASE, "structures_s2.jsonl"), encoding="utf-8")]
    picked = []
    for r in rows:
        if len(picked) >= 11:
            break
        if (r["sha"][:12], r["page"]) in used or r["n_rows"] < 2 or r["n_cols"] < 2:
            continue
        p = doc_path(r["sha"])
        if not p:
            continue
        html, cap = get_html(p, r["page"], r["hash"])
        if not html:
            continue
        if not any(k in (cap or "") for k in ACC):
            continue
        ir = table_ir_from_html(html)
        if not ir:
            continue
        grid = render_table_grid(ir, "T", cap, max_rows=10, max_cell_chars=30)
        vals = [v.strip() for v in re.findall(r"\[R\d+\|C\d+\]([^\[]*)", grid) if v.strip()]
        if not vals:
            continue
        num = sum(1 for v in vals if NUM.match(v.replace("\\", "")))
        if num < len(vals) * 0.3:
            continue
        used.add((r["sha"][:12], r["page"]))
        picked.append({"idx": 300 + len(picked), "sha": r["sha"][:12], "page": r["page"],
                       "caption": (cap or "")[:50], "n_rows": ir.get("n_rows"),
                       "n_cols": ir.get("n_cols"), "hint": r["structure"],
                       "grid": "\n".join(grid.splitlines()[:8])})
    json.dump(picked, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("exported", len(picked))


if __name__ == "__main__":
    main()
