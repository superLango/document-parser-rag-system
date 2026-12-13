#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export 30 data tables (numeric acceptance) for manual category labeling."""
import json
import os
import random
import re
import sys

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

BASE = os.path.expanduser("~/table_survey")
ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.join(BASE, "data30.json")
random.seed(7)
NUM = re.compile(r"^[<>≤≥±\\]?\s*(leqslant|geqslant|pm)?\s*\d")
BAD = ["取样", "检验项目", "标准号", "修订", "版本", "底图", "分类", "封面", "会签", "审批",
       "发放", "零件示例", "文件修改", "目录"]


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
    rows = [json.loads(l) for l in open(os.path.join(BASE, "structures_s2.jsonl"), encoding="utf-8")]
    random.shuffle(rows)
    picked, used_hash = [], set()
    for r in rows:
        if len(picked) >= 30:
            break
        if r["hash"] in used_hash or r["n_rows"] < 2 or r["n_cols"] < 2:
            continue
        p = doc_path(r["sha"])
        if not p:
            continue
        html, cap = get_html(p, r["page"], r["hash"])
        if not html:
            continue
        if any(k in (cap or "") for k in BAD):
            continue
        ir = table_ir_from_html(html)
        if not ir:
            continue
        grid = render_table_grid(ir, "T", cap, max_rows=10, max_cell_chars=30)
        body = grid.splitlines()[1:]
        vals = re.findall(r"\[R\d+\|C\d+\]([^\[]*)", "\n".join(body))
        vals = [v.strip() for v in vals if v.strip()]
        if not vals:
            continue
        num = sum(1 for v in vals if NUM.match(v.replace("\\", "")))
        if num < len(vals) * 0.3:
            continue
        used_hash.add(r["hash"])
        picked.append({"idx": 200 + len(picked), "sha": r["sha"][:12], "page": r["page"],
                       "caption": (cap or "")[:50], "n_rows": ir.get("n_rows"),
                       "n_cols": ir.get("n_cols"), "hint": r["structure"],
                       "grid": "\n".join(grid.splitlines()[:9])})
    json.dump(picked, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("exported", len(picked))


if __name__ == "__main__":
    main()
