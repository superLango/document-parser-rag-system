#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Survey MinerU parsed tables on DGX01: types, formats, merged headers, duplicates."""
import hashlib
import json
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
OUT = os.path.join(os.path.expanduser("~"), "table_survey")
os.makedirs(OUT, exist_ok=True)

RANGE_RE = re.compile(r"\d+(?:\.\d+)?\s*[~～\-—]\s*\d+(?:\.\d+)?")
NUM_RE = re.compile(r"^[<>≤≥]?\s*\d+(?:\.\d+)?$")
LEQ_RE = re.compile(r"(≤|≥|≤|≥|小于|大于|不大于|不小于|\+/-|±)")

KW = {
    "chem": ["化学成分", "元素", "含量", "wt.%", "wt%"],
    "mech": ["抗拉", "屈服", "伸长", "收缩", "冲击", "硬度", "断裂韧", "应力", "持久", "蠕变"],
    "heat": ["热处理", "固溶", "时效", "淬火", "回火", "退火", "正火", "保温", "冷却"],
    "inspect": ["检验项目", "取样", "试验方法", "检验方法", "验收"],
    "dim": ["尺寸", "外径", "壁厚", "公差", "直径", "长度", "宽度"],
    "ndt": ["超声", "探伤", "磁粉", "射线", "渗透"],
    "micro": ["晶粒", "组织", "夹杂", "低倍", "高倍", "显微", "铁素体", "相"],
}


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cur = None
        self.cell = None
        self.buf = []
        self.rowspan = 1
        self.colspan = 1

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self.cur = []
        elif tag in ("td", "th"):
            self.cell = True
            self.buf = []
            try:
                self.rowspan = int(a.get("rowspan", 1))
            except Exception:
                self.rowspan = 1
            try:
                self.colspan = int(a.get("colspan", 1))
            except Exception:
                self.colspan = 1
        elif tag == "br" and self.cell is not None:
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell:
            self.cur.append({"text": "".join(self.buf).strip(),
                             "rowspan": self.rowspan, "colspan": self.colspan})
            self.cell = None
        elif tag == "tr" and self.cur is not None:
            self.rows.append(self.cur)
            self.cur = None

    def handle_data(self, data):
        if self.cell is not None:
            self.buf.append(data)


def grid(rows):
    """Expand rowspan/colspan into a text grid; return grid + span counts."""
    occ = {}
    max_c = 0
    span_r = span_c = 0
    for ri, row in enumerate(rows):
        ci = 0
        for cell in row:
            while (ri, ci) in occ:
                ci += 1
            t = cell["text"]
            rs, cs = max(1, cell["rowspan"]), max(1, cell["colspan"])
            span_r = max(span_r, rs)
            span_c = max(span_c, cs)
            for dr in range(rs):
                for dc in range(cs):
                    occ[(ri + dr, ci + dc)] = t if (dr == 0 and dc == 0) else ""
            ci += cs
        max_c = max(max_c, ci)
    n_rows = len(rows)
    g = [[occ.get((r, c), "") for c in range(max_c)] for r in range(n_rows)]
    return g, span_r, span_c


def table_type(caption, g):
    head = " ".join(caption or "")
    first = " ".join(" ".join(r) for r in g[:3])
    text = head + " " + first
    for t in ("chem", "mech", "heat", "inspect", "dim", "ndt", "micro"):
        if any(k.lower() in text.lower() for k in KW[t]):
            return t
    return "other"


def table_format(g, span_c):
    n_rows = len(g)
    n_cols = max((len(r) for r in g), default=0)
    if n_cols >= 25:
        return "wide"
    if span_c >= 3:
        return "side_by_side"
    if n_rows >= 12 and n_cols <= 8:
        return "long"
    if n_rows <= 4 and n_cols >= 6:
        return "record"
    return "normal"


def analyse_doc(path, sha, tier):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return []
    out = []
    for p in d.get("pages") or []:
        for b in p.get("blocks") or []:
            if b.get("type") != "table":
                continue
            html = ""
            caption = ""
            for c in b.get("content") or []:
                if c.get("type") == "table_body":
                    html = c.get("content") or ""
                elif c.get("type") == "table_caption":
                    for x in c.get("content") or []:
                        if x.get("type") == "text":
                            caption += x.get("content") or ""
            if not html:
                continue
            tp = TableParser()
            try:
                tp.feed(html)
            except Exception:
                continue
            g, sr, sc = grid(tp.rows)
            if not g or not g[0]:
                continue
            cells = [c for r in g for c in r if c]
            n = max(1, len(cells))
            nums = sum(1 for c in cells if NUM_RE.match(c))
            ranges = sum(1 for c in cells if RANGE_RE.search(c))
            leq = sum(1 for c in cells if LEQ_RE.search(c))
            hdr_rows = 0
            for r in g[:3]:
                nonnum = sum(1 for c in r if c and not NUM_RE.match(c))
                if nonnum >= max(1, len([c for c in r if c]) * 0.5):
                    hdr_rows += 1
                else:
                    break
            rec = {
                "sha": sha, "tier": tier, "page": p.get("page_idx"),
                "caption": caption[:80], "n_rows": len(g), "n_cols": len(g[0]),
                "max_rowspan": sr, "max_colspan": sc, "header_rows": hdr_rows,
                "num_pct": round(100.0 * nums / n, 1),
                "range_pct": round(100.0 * ranges / n, 1),
                "leq_pct": round(100.0 * leq / n, 1),
                "type": table_type(caption, g),
                "format": table_format(g, sc),
                "hash": hashlib.md5(html.encode("utf-8", "ignore")).hexdigest()[:16],
                "sample": [r[:6] for r in g[:3]],
            }
            out.append(rec)
    return out


def main():
    docs = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        parts = dirpath.split(os.sep)
        # .../parsed/<2>/<sha>/<tier>
        if len(parts) < 3:
            continue
        tier = parts[-1]
        if tier not in ("advanced", "flash"):
            continue
        sha = parts[-2]
        for fn in filenames:
            if not fn.endswith(".json"):
                continue
            cur = docs.setdefault(sha, {})
            # prefer latest file per tier
            old = cur.get(tier)
            if old is None or fn > old[0]:
                cur[tier] = (fn, os.path.join(dirpath, fn))
    rows = []
    total_docs = len(docs)
    for i, (sha, tiers) in enumerate(sorted(docs.items())):
        tier = "advanced" if "advanced" in tiers else "flash"
        rows.extend(analyse_doc(tiers[tier][1], sha, tier))
        if (i + 1) % 200 == 0:
            print("docs", i + 1, "/", total_docs, "tables", len(rows), flush=True)
    with open(os.path.join(OUT, "tables.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {
        "docs": total_docs,
        "tables": len(rows),
        "docs_with_tables": len({r["sha"] for r in rows}),
        "unique_html": len({r["hash"] for r in rows}),
        "by_type": {},
        "by_format": {},
        "tier": {},
        "merged_header_pct": round(100.0 * sum(1 for r in rows if r["max_colspan"] > 1) / max(1, len(rows)), 1),
        "multirow_header_pct": round(100.0 * sum(1 for r in rows if r["header_rows"] >= 2) / max(1, len(rows)), 1),
        "range_pct": round(100.0 * sum(1 for r in rows if r["range_pct"] > 0) / max(1, len(rows)), 1),
    }
    for k in ("type", "format", "tier"):
        c = {}
        for r in rows:
            c[r[k]] = c.get(r[k], 0) + 1
        summary["by_type" if k == "type" else ("by_format" if k == "format" else "tier")] = c
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("DONE")


if __name__ == "__main__":
    main()
