#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic validator for S5-B1 TablePlan (semantic rule codes)."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEM = os.path.join(ROOT, "_shared", "table_semantics.json")


def load_sem():
    try:
        return json.load(open(SEM, encoding="utf-8"))
    except Exception:
        return {}


def grid_cells(text):
    d = {}
    for m in re.finditer(r"\[R(\d+)\|C(\d+)\]([^\[]*)", text or ""):
        d[(int(m.group(1)), int(m.group(2)))] = m.group(3).strip()
    return d


def header_text(g, row=0):
    return " ".join(v for (r, c), v in g.items() if r == row)


def check_b1(plan, tables, category="", errors=None):
    errs = errors if errors is not None else []
    sem = load_sem()

    def add(code, path, detail=""):
        errs.append({"code": code, "path": path, "detail": str(detail)[:80]})

    if not isinstance(plan, dict):
        add("NOT_JSON", "$")
        return errs
    grids = {t.get("table_id"): grid_cells(t.get("grid_text")) for t in tables or []}
    for t in plan.get("tables") or []:
        tid = t.get("table_id")
        g = grids.get(tid) or {}
        hdr = header_text(g)
        blocks = t.get("blocks") or []
        if not hdr:
            continue
        has_op = any(w in hdr for w in (sem.get("operator_words") or {}))
        has_temp = any(w in hdr for w in sem.get("temperature_words") or [])
        has_cond = any(w in hdr for w in ("热暴露", "冷却", "应力", "σ", "时间"))
        for j, b in enumerate(blocks):
            cols = b.get("columns") or []
            if has_op and not any(c.get("value_operator") for c in cols) \
                    and not b.get("row_value_operators"):
                add("MISSING_OPERATOR", "%s[%d]" % (tid, j), hdr[:40])
            if has_temp and not any(a.get("attr_kind") == "temperature"
                                    for a in b.get("column_attrs") or []):
                add("TEMPERATURE_UNMAPPED", "%s[%d]" % (tid, j))
            if has_cond and not (b.get("condition_columns") or b.get("column_attrs")):
                add("MISSING_CONDITION", "%s[%d]" % (tid, j))
            for it in b.get("item_groups") or []:
                name = str(it.get("name") or "")
                if category == "室温拉伸" and ("缺口" in name or "缺强比" in name):
                    add("ITEM_CATEGORY_MISMATCH", "%s[%d]" % (tid, j), name)
            for c in cols:
                if str(c.get("name") or "") in ("HBW", "HRC", "HV") and not c.get("unit"):
                    add("UNIT_MISSING", "%s[%d]" % (tid, j), c.get("name"))
        if category == "热处理制度" and not (t.get("schema") == "heat_treatment_v1"
                                             and (t.get("heat_treatment") or {}).get("field_bindings")):
            add("HEAT_FIELD_MISSING", tid)
    return errs


if __name__ == "__main__":
    import sys
    plan = json.load(open(sys.argv[1], encoding="utf-8"))
    print(json.dumps(check_b1(plan.get("plan") or plan, []), ensure_ascii=False, indent=2))
