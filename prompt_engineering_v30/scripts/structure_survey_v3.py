#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Structure survey v3: fixed precedence + checklist/continuation/cross-tab detection."""
import hashlib
import json
import os
import re
from html.parser import HTMLParser

ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.join(os.path.expanduser("~"), "table_survey")
NUM_RE = re.compile(r"^[<>≤≥]?\s*\d+(?:\.\d+)?$")
GRADE_RE = re.compile(
    r"^(?:[A-Z]{1,4}\d|[0-9]?[A-Z]?Cr|H\d{3,4}|UNS\s?[A-Z]\d{5}|GH\d{4}|TC\d|TA\d|Ti-?\d|Q\d{3}|"
    r"\d{2}#|45#|20#|S\d{3}|A\d{3}|B\d{3}|C\d{3}|D\d{3}|E\d{3})", re.I)
META_KW = ["修订记录", "版本记录", "会签", "审批", "批准", "封面", "文件编号", "ncr", "更改记录",
           "修改记录", "编制", "校对", "标准化", "审核", "record of revision"]
TICK = {"√", "✓", "×", "✕", "○", "●", "△", "▲", "☆", "★"}


class TP(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.cur, self.cell, self.buf = [], None, None, []
        self.rs = self.cs = 1

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self.cur = []
        elif tag in ("td", "th"):
            self.cell = True
            self.buf = []
            try:
                self.rs = int(a.get("rowspan", 1))
            except Exception:
                self.rs = 1
            try:
                self.cs = int(a.get("colspan", 1))
            except Exception:
                self.cs = 1
        elif tag == "br" and self.cell is not None:
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell:
            self.cur.append({"t": "".join(self.buf).strip(), "rs": self.rs, "cs": self.cs})
            self.cell = None
        elif tag == "tr" and self.cur is not None:
            self.rows.append(self.cur)
            self.cur = None

    def handle_data(self, data):
        if self.cell is not None:
            self.buf.append(data)


def expand(rows):
    occ, maxc = {}, 0
    for ri, row in enumerate(rows):
        ci = 0
        for c in row:
            while (ri, ci) in occ:
                ci += 1
            for dr in range(max(1, c["rs"])):
                for dc in range(max(1, c["cs"])):
                    occ[(ri + dr, ci + dc)] = c["t"] if (dr == 0 and dc == 0) else ""
            ci += max(1, c["cs"])
        maxc = max(maxc, ci)
    return [[occ.get((r, c), "") for c in range(maxc)] for r in range(len(rows))]


def header_rows(g):
    n = 0
    for r in g[:3]:
        vals = [c for c in r if c]
        if not vals:
            break
        nonnum = sum(1 for c in vals if not NUM_RE.match(c))
        if nonnum >= max(1, len(vals) * 0.5):
            n += 1
        else:
            break
    return n


def classify(tp, g, caption):
    n_rows, n_cols = len(g), max((len(r) for r in g), default=0)
    h = header_rows(g)
    body = g[h:]
    cap = (caption or "").lower()
    flat = " ".join(" ".join(r) for r in g[:3]).lower()
    allt = cap + " " + flat
    cells = [c for r in g for c in r if c]

    if any(k in allt for k in META_KW):
        return "S10_meta"
    nonempty = sum(1 for c in cells if c)
    total_cells = sum(len(r) for r in g) or 1
    if nonempty < total_cells * 0.4 and (
            "公司" in flat or "技术条件" in flat or "发放" in flat):
        return "S10_meta"
    if h >= 1 and ("续" in (caption or "")) and n_rows <= 8:
        return "S12_continuation"
    if cells:
        tick = sum(1 for c in cells if c.strip() in TICK)
        if tick >= max(3, len(cells) * 0.15):
            return "S11_checklist"
    if n_cols == 2 and n_rows <= 6:
        return "S9_key_value"
    if n_cols >= 5 and len(body) <= 2:
        return "S1_record_transposed"
    col0 = [r[0] for r in body if r and r[0]]
    row0 = g[0] if g else []
    nonnum0 = sum(1 for c in col0 if c and not NUM_RE.match(c))
    numrow0 = sum(1 for c in row0 if c and NUM_RE.match(c))
    if col0 and nonnum0 >= max(1, len(col0) * 0.6) and numrow0 >= max(1, len(row0) * 0.3):
        return "S7_rotated_header"
    grades = sum(1 for c in col0 if GRADE_RE.match(c))
    if col0 and n_cols >= 3 and grades >= max(1, len(col0) * 0.4) and not any(
            k in flat for k in ("图号", "名称", "序号", "文件")):
        return "S2_grade_wide"
    groups = sum(1 for c in (tp.rows[0] if tp.rows else []) if c["cs"] >= 2)
    if groups >= 2:
        return "S4_side_by_side"
    if any(c["cs"] > 1 or c["rs"] > 1 for r in tp.rows[h:] for c in r):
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
            tp = TP()
            try:
                tp.feed(html)
            except Exception:
                continue
            g = expand(tp.rows)
            if not g or not g[0]:
                continue
            st = classify(tp, g, cap)
            out.append({
                "sha": sha, "tier": tier, "page": p.get("page_idx"),
                "caption": cap[:60], "structure": st,
                "n_rows": len(g), "n_cols": len(g[0]),
                "header_rows": header_rows(g),
                "hash": hashlib.md5(html.encode("utf-8", "ignore")).hexdigest()[:16],
                "sample": [r[:5] for r in g[:3]],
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
    with open(os.path.join(OUT, "structures_v3.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    from collections import Counter
    c = Counter(r["structure"] for r in rows)
    print(json.dumps({"docs": len(docs), "tables": len(rows),
                      "by_structure": dict(c.most_common())}, ensure_ascii=False, indent=2))
    for st in c:
        ex = [r for r in rows if r["structure"] == st][:2]
        print("##", st)
        for r in ex:
            print("  ", r["n_rows"], "x", r["n_cols"], "h", r["header_rows"], "|",
                  r["caption"][:24], "|", r["sample"][:1])
    print("DONE")


if __name__ == "__main__":
    main()
