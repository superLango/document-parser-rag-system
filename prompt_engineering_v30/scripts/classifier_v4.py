#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Classifier v4 (post-S2, axis-first; merged = modifier) for the 100 annotated tables."""
import json
import os
import re
import sys

sys.path.insert(0, "/home/grainuser/s2mod")
from table_ir import table_ir_from_html          # noqa: E402
from table_render import render_table_grid       # noqa: E402

BASE = os.path.expanduser("~/table_survey")
ROOT = os.path.expanduser("~/.mineru/doclib/parsed")
NUM_RE = re.compile(r"^[<>≤≥]?\s*\d+(?:\.\d+)?$")
RANGE_RE = re.compile(r"\d+(?:\.\d+)?\s*[~～\-—]\s*\d+(?:\.\d+)?")


def modifiers(ir):
    rc = rows_of(ir)
    h = int(ir.get("header_rows") or 0)
    mods = []
    body = rc[h:]
    for row in body:
        for x in row:
            try:
                if int(x.get("rowspan", 1)) > 1 or int(x.get("colspan", 1)) > 1:
                    mods.append("M1")
                    break
            except Exception:
                pass
        if "M1" in mods:
            break
    if h >= 2:
        mods.append("M2")
    texts = [(x.get("text") or "") for row in rc for x in row]
    if any(RANGE_RE.search(t) for t in texts):
        mods.append("M3")
    if any(k in t for t in texts for k in ("纵向", "横向", "弦向", "纵", "横", "L,C", "L/C")):
        mods.append("M4")
    return mods
GRADE_RE = re.compile(
    r"^(?:[A-Z]{1,4}\d|[0-9]?[A-Z]?Cr|H\d{3,4}|UNS\s?[A-Z]\d{5}|GH\d{4}|TC\d|TA\d|Q\d{3}|"
    r"\d{2}#|45#|20#|S\d{3}|A\d{3}|B\d{3}|C\d{3}|D\d{3}|E\d{3}|NS\d|N\d|TP\d)", re.I)
META_KW = ["修改记录", "版本记录", "会签", "审批", "批准", "封面", "文件编号", "文件编码",
           "ncr", "更改记录", "修改记录", "编制", "校对", "标准化", "审核", "签署", "签字",
           "发放单位", "版次", "公司", "co., ltd", "record of revision", "状态:cfc", "状态: cfc",
           "更改内容", "更改人", "更改单号", "revision", "specification"]
ITEM_KW = ["试验项目", "检验项目", "项目", "试验名称", "工艺", "工步", "材料牌号", "牌号", "元素"]
TICK = {"√", "✓", "×", "✕", "○", "●", "△", "▲", "☆", "★"}


def rows_of(ir):
    return ir.get("rows") or []


def text_at(rc, r, c):
    for x in rc[r]:
        if int(x.get("col", -1)) == c:
            return (x.get("text") or "").strip()
    return ""


def col_values(rc, c):
    out = []
    for row in rc:
        for x in row:
            if int(x.get("col", -1)) == c:
                if (x.get("text") or "").strip():
                    out.append((x.get("text") or "").strip())
                break
    return out


def classify(ir, cap):
    rc = rows_of(ir)
    n_rows = int(ir.get("n_rows") or len(rc))
    n_cols = int(ir.get("n_cols") or (max((int(x.get("col", 0)) for row in rc for x in row), default=0) + 1))
    h = int(ir.get("header_rows") or 0)
    cap = cap or ""
    flat = " ".join((x.get("text") or "") for row in rc[:4] for x in row).lower()
    allt = (cap + " " + flat).lower()
    texts = [(x.get("text") or "").strip() for row in rc for x in row]
    nonempty = [t for t in texts if t]
    total = max(1, len(texts))
    body = rc[h:] if h < len(rc) else rc[1:]

    def num(t):
        return bool(NUM_RE.match(t))

    # helpers
    head_txt = " ".join((x.get("text") or "") for row in rc[:2] for x in row)
    c0_all = col_values(rc, 0)
    c0_body = c0_all[h:]

    def is_elem(v):
        return bool(re.fullmatch(r"[A-Z][a-z]?", v))

    # 1 meta
    if any(k in allt for k in META_KW):
        return "P12_meta"
    if len(nonempty) < total * 0.35 and n_rows <= 4:
        return "P12_meta"
    sig = sum(1 for k in ("编号", "版次", "状态", "公司", "approval", "approved", "revision", "page")
              if k in allt)
    if n_rows <= 3 and sig >= 2:
        return "P12_meta"
    # 2 checklist
    if nonempty and sum(1 for t in nonempty if t in TICK) >= max(3, len(nonempty) * 0.15):
        return "P10_checklist"
    # 3 key-value
    if n_cols == 2 and n_rows <= 6:
        return "P7_key_value"
    # 4 multi-block: explicit 元素/含量 or generic alternating (text row, numeric row)
    pairs = 0
    for i in range(len(rc) - 1):
        head = " ".join((x.get("text") or "") for x in rc[i])
        nxt = " ".join((x.get("text") or "") for x in rc[i + 1])
        if "元素" in head and "含量" in nxt:
            pairs += 1
    if pairs < 2 and n_cols >= 4:
        alt = 0
        for i in range(0, len(rc) - 1, 2):
            a = [(x.get("text") or "").strip() for x in rc[i] if (x.get("text") or "").strip()]
            b = [(x.get("text") or "").strip() for x in rc[i + 1] if (x.get("text") or "").strip()]
            if a and b and sum(1 for v in a if not num(v)) >= len(a) * 0.7 and \
                    sum(1 for v in b if num(v)) >= len(b) * 0.5:
                alt += 1
        pairs += alt
    if pairs >= 2:
        return "P5_multi_block"
    # 5 grade wide (before record)
    grade_head = any(k in head_txt for k in ("牌号", "钢号", "材料牌号", "Grade", "Designation"))
    elem_major = bool(c0_body) and sum(1 for v in c0_body if is_elem(v)) >= max(1, len(c0_body) * 0.5)
    c0_grade = bool(c0_body) and sum(1 for v in c0_body if GRADE_RE.match(v)) >= max(1, len(c0_body) * 0.4)
    if n_cols >= 3 and (c0_grade or (grade_head and not elem_major)):
        return "P1_grade_wide"
    # 6 explicit item headers
    if n_rows >= 3 and any(k in allt for k in ("试验项目", "检验项目", "试验名称", "试验类型", "检验名称")):
        return "P2_item_rows"
    # 7 first cell is a record id
    first = ""
    for x in rc[0]:
        if int(x.get("col", -1)) == 0:
            first = (x.get("text") or "").strip()
            break
    if first in ("序号", "工步", "产品", "产品名称", "材料名称", "产品类型", "零件名称") and n_rows >= 2:
        return "P3_record_transposed"
    # 8 few rows many cols (matrix if row0 is numeric/condition)
    if n_rows <= 3 and n_cols >= 5:
        row0 = [(x.get("text") or "").strip() for x in rc[0] if (x.get("text") or "").strip()]
        if row0 and sum(1 for v in row0 if num(v)) >= len(row0) * 0.5:
            return "P2_item_rows"
        return "P3_record_transposed"
    if n_rows <= 4 and n_cols <= 4 and len(body) <= 1:
        return "P3_record_transposed"
    # 9 long list (only list-like first cell)
    if n_rows >= 8 and n_cols <= 3 and first in ("序号", "编号", "No.", "Item", "名称", "文件名称", "Title"):
        return "P6_long_list"
    # 10 item rows by repetition / keywords
    c0_all = col_values(rc, 0)
    dup = len(c0_all) - len(set(c0_all))
    if n_rows >= 3 and (dup >= max(1, len(c0_all) * 0.3) or any(k in allt for k in ITEM_KW)):
        return "P2_item_rows"
    if n_rows <= 3:
        return "P3_record_transposed"
    return "P2_item_rows"


def load_tables():
    full = {}
    for line in open(os.path.join(BASE, "structures_s2.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        full[r["sha"][:12]] = r["sha"]
    probes = json.load(open(os.path.join(BASE, "annot100.json"), encoding="utf-8"))
    out = []
    for p in probes:
        path = None
        for tier in ("advanced", "flash"):
            d = os.path.join(ROOT, full.get(p["sha"], p["sha"])[:2],
                             full.get(p["sha"], p["sha"]), tier)
            if os.path.isdir(d):
                fs = sorted(f for f in os.listdir(d) if f.endswith(".json"))
                if fs:
                    path = os.path.join(d, fs[-1])
                    break
        if not path:
            continue
        try:
            doc = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        for pg in doc.get("pages") or []:
            if pg.get("page_idx") != p["page"]:
                continue
            for b in pg.get("blocks") or []:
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
                if int(ir.get("n_rows") or 0) == p["n_rows"] and int(ir.get("n_cols") or 0) == p["n_cols"]:
                    out.append({"idx": p["idx"], "pred": classify(ir, cap),
                                "mods": modifiers(ir), "cap": cap[:40]})
                    break
    return out


if __name__ == "__main__":
    rows = load_tables()
    json.dump(rows, open(os.path.join(BASE, "pred_v4.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("preds", len(rows))
