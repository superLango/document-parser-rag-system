#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal S6 executor for the b1_extended_tableplan_v1 contract (smoke only).

Supports:
  - wide tables with item_groups(cols) / row_axis item|grade / column_attrs
  - heat tables with heat_treatment.field_bindings (row_key / column_attr / record_columns)
  - cell_value_replacements, LaTeX clean, simple range heuristic
"""
import argparse
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)


def load_vocab(category):
    try:
        items = json.load(open(os.path.join(ROOT, "s3_categories", "category_items.json"), encoding="utf-8"))
        return [str(x) for x in (items.get(category) or {}).get("items") or []]
    except Exception:
        return []


def normalize_name(name, vocab):
    """Map an extracted item name to the category item vocabulary.

    Order: exact -> same core (text before parenthesis) -> symbol alias -> original.
    """
    name = str(name or "").strip()
    if not name or not vocab:
        return name
    if name in vocab:
        return name
    core = re.split(r"[（(]", name)[0].strip()
    sym = ""
    m = re.search(r"[（(]([^）)]+)[）)]", name)
    if m:
        sym = m.group(1).strip()
    sym_alias = {"δ5": "A", "δ5%": "A", "A5": "A", "σb": "Rm", "UTS": "Rm",
                 "Rp0.2": "Rp0.02", "ψ": "Z"}
    sym = sym_alias.get(sym, sym)
    PREF = {"抗拉强度": "Rm", "屈服强度": "Rp0.02", "断后伸长率": "A", "断面收缩率": "Z"}
    same_core = [v for v in vocab
                 if re.split(r"[（(]", v)[0].strip() == core or v.startswith(core)]
    if same_core:
        pref = PREF.get(core)
        if pref:
            for v in same_core:
                if pref in v:
                    return v
        if sym:
            for v in same_core:
                if "(%s)" % sym in v or "（%s）" % sym in v:
                    return v
        for v in same_core:
            if re.search(r"[（(][^）)]+[）)]", v):
                return v
        return same_core[0]
    if sym:
        for v in vocab:
            if "(%s)" % sym in v or "（%s）" % sym in v:
                return v
    return name


PTR_RE = re.compile(r"^(按|见|应符合|参照|依据).{0,24}(章|条|规定|执行)|不要求(试验|检验)")


def is_pointer_text(v):
    return bool(PTR_RE.search(str(v or "")))


def clean_name(v):
    s0 = str(v or "").strip()
    s0 = re.sub(r"\^\{\s*\\?circ\s*\}", "°", s0)
    s0 = re.sub(r"\^\{([^{}]*)\}", r"\1", s0)
    s0 = re.sub(r"\{([^{}]*)\}", r"\1", s0)
    s0 = s0.replace("，", "").rstrip(" ,;；")
    s0 = re.sub(r",\s*(MPa|%|mm)?$", "", s0).strip()
    s0 = re.sub(r"\s*(MPa|%)\s*$", "", s0).strip()
    s0 = re.sub(r"\s*[（(]\s*(MPa|%|mm)\s*[)）]\s*$", "", s0).strip()
    s0 = s0.replace("(0.2%偏移量)", "(Rp0.2)")
    return s0


def cell(rows, r, c):
    if r >= len(rows):
        return ""
    row = rows[r]
    if c >= len(row):
        return ""
    x = row[c]
    return str((x.get("text") if isinstance(x, dict) else x) or "").strip()


def clean_val(val, block, col=None):
    reps = block.get("cell_value_replacements") or []
    if isinstance(reps, dict):
        pairs = list(reps.items())
    else:
        pairs = [x for x in reps if isinstance(x, (list, tuple)) and len(x) >= 2]
    for a, b in pairs:
        a, b = str(a), str(b)
        if b == "" and any(k in a for k in ("不大于", "不小于", "不超过", "不低于", "≤", "≥", ">=", "<=")):
            continue
        val = val.replace(a, b)
    for a, b in (("\\leqslant", "≤"), ("\\geqslant", "≥"), ("\\leq", "≤"), ("\\geq", "≥")):
        val = val.replace(a, b)
    val = re.sub(r"^(not_more_than|not_greater_than|no_more_than|at_most|max)\s*", "≤", val, flags=re.I)
    val = re.sub(r"^(not_less_than|no_less_than|at_least|min)\s*", "≥", val, flags=re.I)
    _dop = str(block.get("default_operator") or "")
    if _dop and re.match(r"^\s*\d+(\.\d+)?$", val):
        val = _dop + val
    for a, b in (("不大于", "≤"), ("不小于", "≥"), ("不超过", "≤"), ("不低于", "≥"),
                 ("小于等于", "≤"), ("大于等于", "≥"), (">=", "≥"), ("<=", "≤")):
        val = val.replace(a, b)
    rx = block.get("cell_value_regex")
    if isinstance(rx, dict) and rx:
        rx = rx.get(str(col)) or next((v for k, v in rx.items()
                                       if not str(k).endswith("_d") and isinstance(v, str)), None)
    elif isinstance(rx, list) and rx:
        rx = rx[0]
    if rx and val:
        try:
            m = re.search(str(rx), val)
            if m:
                val = m.group(1) if m.groups() else m.group(0)
        except Exception:
            pass
    return val


def records_from_items(rows, block, table_id):
    out = []
    dr = block.get("data_rows") or {}
    r0, r1 = int(dr.get("from", 0)), int(dr.get("to", -1))
    r0 = max(0, r0)
    r1 = min(r1, len(rows) - 1)
    if r1 < r0:
        return []
    axis = block.get("row_axis") or {}
    items = [x for x in (block.get("item_groups") or []) if x.get("cols")]
    attrs = block.get("column_attrs") or []
    cols_meta = {c.get("col"): c for c in (block.get("columns") or [])}
    _existing = {int(c) for it in items for c in (it.get("cols") or [])}
    for rp in block.get("range_pairs") or []:
        try:
            lo = int(rp.get("min_col"))
            hi = int(rp.get("max_col"))
        except Exception:
            continue
        if lo in _existing:
            continue
        nm = rp.get("name") or (cols_meta.get(lo) or {}).get("name") or ""
        items.append({"name": nm, "cols": [lo], "_range_max": hi,
                      "unit": rp.get("unit") or (cols_meta.get(lo) or {}).get("unit") or ""})
        _existing.add(lo)
    row_ops = {}
    _rvo = block.get("row_value_operators") or []
    if isinstance(_rvo, dict):
        _rvo = [{"row": k, "operator": v} for k, v in _rvo.items()]
    for ro in _rvo:
        try:
            row_ops[int(ro.get("row"))] = str(ro.get("operator") or "")
        except Exception:
            pass

    def apply_row_op(rec, r):
        op = (row_ops.get(r) or "").strip().lower()
        op = {">=": "≥", "<=": "≤", "ge": "≥", "le": "≤", "gt": ">", "lt": "<",
              "not_more_than": "≤", "not_greater_than": "≤", "no_more_than": "≤",
              "at_most": "≤", "max": "≤",
              "not_less_than": "≥", "no_less_than": "≥", "at_least": "≥",
              "min": "≥"}.get(op, op)
        val = rec.get("标准要求") or ""
        if op and val and not any(s in val for s in ("≤", "≥", "<", ">", "~", "～")):
            rec["标准要求"] = op + val

    def passes(rec):
        for k, vals in (block.get("record_filters") or {}).items():
            if str(rec.get(k) or "") in [str(v) for v in (vals or [])]:
                return False
        return True

    def split_grade(rec):
        g = str(rec.get("材料牌号") or "")
        if " " in g:
            head, tail = g.split(" ", 1)
            if any(k in tail for k in ("分析", "状态", "退火", "固溶", "淬火", "回火", "正火")):
                rec["材料牌号"] = head
                rec.setdefault("分析类型" if "分析" in tail else "试样状态", tail.strip())
    filters = block.get("row_filter") or []
    if isinstance(filters, str):
        filters = [filters]
    filters = [str(f) for f in filters if f] + [
        "^按.*比例", "^(注|说明|备注|合计|小计)", r"\(\d+\)", r"^\(?[一二三四五六七八九十]+[\)）]"]
    for r in range(r0, r1 + 1):
        _label = " ".join(cell(rows, r, c) for c in range(0, min(2, len(rows[r]))))
        if any(re.search(f, _label) for f in filters):
            continue
        base = {}
        if axis.get("role") == "grade":
            base["材料牌号"] = cell(rows, r, int(axis.get("col", 0)))
        elif axis.get("role") == "item":
            base["项目名称"] = cell(rows, r, int(axis.get("col", 0)))
        elif axis.get("role") == "temperature":
            base["试验温度"] = cell(rows, r, int(axis.get("col", 0)))
        elif axis.get("role") == "direction":
            base["取样方向"] = cell(rows, r, int(axis.get("col", 0)))
        if not base.get("材料牌号") and block.get("default_grade"):
            base["材料牌号"] = block.get("default_grade")
        _gv = str(base.get("材料牌号") or "")
        if _gv and (len(_gv) > 28 or any(p in _gv for p in ("。", "；"))):
            continue
        for at in attrs:
            kind = at.get("attr_kind")
            if kind == "grade" and axis.get("role") == "grade":
                continue
            if int(at.get("col", -1)) == int(axis.get("col", -2)):
                continue
            if kind == "grade":
                base["材料牌号"] = at.get("attr_value")
            elif kind == "temperature":
                base["试验温度"] = at.get("attr_value")
            elif kind == "direction":
                base["取样方向"] = at.get("attr_value")
            elif kind == "thickness":
                base["尺寸厚度"] = at.get("attr_value")
            elif kind == "analysis":
                base["取样说明"] = at.get("attr_value")
        if not items and block.get("record_columns") and int(axis.get("col") or -1) < 0 and r1 == r0:
            # transposed table: each column is an item (element), one data row
            for c in block.get("columns") or []:
                if c.get("role") != "item":
                    continue
                if int(c.get("col", -1)) not in [int(x) for x in (block.get("record_columns") or [])]:
                    continue
                val = clean_val(cell(rows, r0, int(c.get("col"))), block)
                if not val or val in ("-", "—", "/", "--", "——", "－"):
                    continue
                rec = dict(base)
                rec["项目名称"] = c.get("name") or ""
                rec["标准要求"] = val
                rec["单位"] = c.get("unit") or ""
                split_grade(rec)
                if rec.get("项目名称"):
                    rec["项目名称"] = clean_name(rec.get("项目名称"))
                rec["_table"] = table_id
                rec["_row"] = r0
                rec["_col"] = int(c.get("col"))
                apply_row_op(rec, r0)
                out.append(rec)
            return out
        if not items and block.get("record_columns") and (
                axis.get("col") is None or axis.get("role") in (None, "", "none")):
            # text/record-column mode: one record per data row per record column
            for r in range(r0, r1 + 1):
                for col in block.get("record_columns") or []:
                    col = int(col)
                    val = clean_val(cell(rows, r, col), block, col)
                    if not val or val in ("-", "—", "/", "--", "——", "－"):
                        continue
                    if is_pointer_text(val):
                        continue
                    rec = {"项目名称": (cols_meta.get(col) or {}).get("name") or "",
                           "标准要求": val,
                           "单位": (cols_meta.get(col) or {}).get("unit") or ""}
                    for cd in (block.get("condition_columns") or []):
                        ccol = int(cd.get("col", -1))
                        cval = clean_val(cell(rows, r, ccol), block, ccol)
                        if cval:
                            rec[cd.get("name") or "条件"] = cval
                    split_grade(rec)
                    if rec.get("项目名称"):
                        rec["项目名称"] = clean_name(rec.get("项目名称"))
                    rec["_table"] = table_id
                    rec["_row"] = r
                    rec["_col"] = col
                    apply_row_op(rec, r)
                    if passes(rec):
                        out.append(rec)
            return out
        if not items and block.get("record_columns") and axis.get("col") is not None \
                and axis.get("role") == "item":
            # matrix mode: rows are items, record_columns are grade/analysis columns
            cols_meta = {c.get("col"): c for c in (block.get("columns") or [])}
            for r in range(r0, r1 + 1):
                _label2 = " ".join(cell(rows, r, c) for c in range(0, min(2, len(rows[r]))))
                if any(re.search(f, _label2) for f in filters):
                    continue
                name = cell(rows, r, int(axis.get("col", 0)))
                if len(str(name)) > 28 or any(p in str(name) for p in ("。", "；", "，,")):
                    continue
                for col in block.get("record_columns") or []:
                    val = clean_val(cell(rows, r, int(col)), block)
                    if not val or val in ("-", "—", "/", "--", "——", "－"):
                        continue
                    if is_pointer_text(val):
                        continue
                    rec = {"项目名称": name, "标准要求": val}
                    if block.get("default_grade"):
                        rec.setdefault("材料牌号", block.get("default_grade"))
                    meta = cols_meta.get(col) or {}
                    if meta.get("unit"):
                        rec["单位"] = meta.get("unit")
                    for cd in (block.get("condition_columns") or []):
                        ccol = int(cd.get("col", -1))
                        cname = cd.get("name") or "condition"
                        cval = clean_val(cell(rows, r, ccol), block, ccol)
                        if not cval:
                            for hr in sorted(block.get("header_rows") or [], reverse=True):
                                cv = cell(rows, hr, ccol)
                                if cv:
                                    cval = cv
                                    break
                        if cval:
                            if cname in rec:
                                rec[cname] = str(rec[cname]) + "；" + str(cval)
                            else:
                                rec[cname] = cval
                    for at in attrs:
                        if int(at.get("col", -1)) != int(col):
                            continue
                        kind = at.get("attr_kind")
                        if kind == "grade":
                            rec["材料牌号"] = at.get("attr_value")
                        elif kind == "temperature":
                            rec["试验温度"] = at.get("attr_value")
                        elif kind == "direction":
                            rec["取样方向"] = at.get("attr_value")
                        elif kind == "level":
                            rec["项目名称"] = "%s(%s)" % (name, at.get("attr_value"))
                        elif kind == "thickness":
                            rec["尺寸厚度"] = at.get("attr_value")
                        elif kind == "analysis":
                            rec["取样说明"] = at.get("attr_value")
                    split_grade(rec)
                    if rec.get("项目名称"):
                        rec["项目名称"] = clean_name(rec.get("项目名称"))
                    rec["_table"] = table_id
                    rec["_row"] = r
                    rec["_col"] = int(col)
                    apply_row_op(rec, r)
                    if passes(rec):
                        out.append(rec)
            return out
        for it in items:
            for col in it.get("cols") or []:
                val = clean_val(cell(rows, r, int(col)), block, int(col))
                if it.get("_range_max") is not None:
                    hi = clean_val(cell(rows, r, int(it["_range_max"])), block)
                    if val and hi:
                        val = "%s~%s" % (val, hi)
                    elif hi and not val:
                        val = hi
                if not val or val in ("-", "—", "/", "--", "——", "－"):
                    continue
                op = str(it.get("value_operator") or (cols_meta.get(int(col)) or {}).get("value_operator") or "").strip()
                op = op.replace(">=", "≥").replace("<=", "≤")
                if op and re.match(r"^[<>≤≥±]?\s*\d", val) and not any(
                        s in val for s in ("≤", "≥", "<", ">", "~", "～")):
                    val = op + val
                if is_pointer_text(val):
                    continue
                rec = dict(base)
                if it.get("name"):
                    rec["项目名称"] = it.get("name")
                rec["标准要求"] = val
                rec["单位"] = it.get("unit") or ""
                for at in attrs:
                    if int(at.get("col", -1)) != int(col):
                        continue
                    kind = at.get("attr_kind")
                    if kind == "temperature":
                        rec["试验温度"] = at.get("attr_value")
                    elif kind == "direction":
                        rec["取样方向"] = at.get("attr_value")
                    elif kind == "grade":
                        rec["材料牌号"] = at.get("attr_value")
                for cd in (block.get("condition_columns") or []):
                    ccol = int(cd.get("col", -1))
                    cname = cd.get("name") or "条件"
                    cval = clean_val(cell(rows, r, ccol), block)
                    if cname == "尺寸厚度" and re.match(r"^\d+(\.\d+)?$", cval or ""):
                        cval = ""
                    if cval:
                        if cname in rec:
                            rec[cname] = str(rec[cname]) + "；" + str(cval)
                        else:
                            rec[cname] = cval
                split_grade(rec)
                if rec.get("项目名称"):
                    rec["项目名称"] = clean_name(rec.get("项目名称"))
                rec["_table"] = table_id
                rec["_row"] = r
                rec["_col"] = int(col)
                apply_row_op(rec, r)
                if passes(rec):
                    out.append(rec)
    return out


def records_from_heat(rows, block, table_id, heat):
    out = []
    dr = block.get("data_rows") or {}
    r0, r1 = int(dr.get("from", 0)), int(dr.get("to", -1))
    r0 = max(0, r0)
    r1 = min(r1, len(rows) - 1)
    if r1 < r0:
        return []
    header_rows = block.get("header_rows") or []
    hdr = max(header_rows) if header_rows else 0
    bindings = (heat or {}).get("field_bindings") or []
    row_keys = [b for b in bindings if b.get("kind") == "row_key"]
    attrs = [b for b in bindings if b.get("kind") == "column_attr"]
    rec_cols = []
    for b in bindings:
        if b.get("kind") == "record_columns":
            rec_cols.extend(int(c) for c in (b.get("refs") or []))
    rec_cols = sorted(set(rec_cols))
    for r in range(r0, r1 + 1):
        base = {}
        for b in row_keys:
            for c in b.get("refs") or []:
                base[b.get("field") or "行键"] = cell(rows, r, int(c))
        for col in rec_cols:
            rec = dict(base)
            for b in rec_cols_bindings(bindings):
                field = b.get("field") or ""
                rec[field] = clean_val(cell(rows, r, col), block)
            for b in attrs:
                refs = [int(x) for x in (b.get("refs") or [])]
                if not refs:
                    continue
                use_col = col if col in refs else refs[0]
                rec[b.get("field") or ""] = cell(rows, hdr, use_col)
            if rec.get("项目名称"):
                rec["项目名称"] = clean_name(rec.get("项目名称"))
            rec["_table"] = table_id
            rec["_row"] = r
            rec["_col"] = col
            if any(str(v).strip() for k, v in rec.items() if not k.startswith("_")):
                out.append(rec)
    return out


def rec_cols_bindings(bindings):
    return [b for b in bindings if b.get("kind") == "record_columns"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--category", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--index", default=os.path.join(REPO, "V2/data/b1_183_index"))
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    doc = json.load(open(os.path.join(a.index, a.doc, "structure_chunks.json"), encoding="utf-8"))
    tables = {c["chunk_id"]: c for c in doc.get("chunks") or [] if c.get("chunk_type") == "table"}
    plan = json.load(open(a.plan, encoding="utf-8")).get("plan") or {}

    records, skipped = [], 0
    vocab = load_vocab(a.category)
    for t in plan.get("tables") or []:
        tid = t.get("table_id")
        ti = (tables.get(tid) or {}).get("table_ir") or {}
        rows = ti.get("rows") or []
        for b in t.get("blocks") or []:
            if t.get("schema") == "heat_treatment_v1" and t.get("heat_treatment"):
                records.extend(records_from_heat(rows, b, tid, t.get("heat_treatment")))
                continue
            got = records_from_items(rows, b, tid)
            if not got:
                skipped += 1
            records.extend(got)

    expected = 0
    for t in plan.get("tables") or []:
        for b in t.get("blocks") or []:
            dr = b.get("data_rows") or {}
            rows = max(0, int(dr.get("to", 0)) - int(dr.get("from", 0)) + 1)
            items = max(1, len(b.get("item_groups") or []))
            if not b.get("item_groups") and b.get("record_columns") and (b.get("row_axis") or {}).get("col") is not None:
                items = max(1, len(b.get("record_columns") or []))
            expected += rows * items
    out = {"doc": a.doc, "category": a.category, "count": len(records),
           "expected_max": expected, "sanity_ok": len(records) <= max(5, expected * 2),
           "skipped_blocks": skipped, "records": records}
    print(json.dumps({k: out[k] for k in ("doc", "category", "count", "skipped_blocks")},
                     ensure_ascii=False, indent=2))
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
