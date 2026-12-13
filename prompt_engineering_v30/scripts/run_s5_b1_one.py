#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run S5-B1 (TablePlan) for one (doc, category) on a vLLM endpoint."""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(REPO, "V2", "impl", "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from table_render import render_table_grid  # noqa: E402
from item_vocab import load_vocab, normalize_name  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "validators"))
from validate_s5_b1 import check_b1  # noqa: E402

GRID_RE = re.compile(r"\[R(\d+)\|C(\d+)\]([^\[]*)")
AXIS_LABELS = ("元素", "项目", "名称", "项目名称")


def build_tables(chunks):
    out = []
    for c in chunks:
        if c.get("chunk_type") != "table":
            continue
        ti = c.get("table_ir") or {}
        if not ti.get("rows"):
            continue
        ncols = ti.get("n_cols") or 0
        hp = ti.get("header_paths") or []
        gtext = render_table_grid(ti, c.get("chunk_id"), c.get("title") or "",
                                  max_rows=0, max_cell_chars=0)
        grid = parse_grid(gtext)
        hn = int(ti.get("header_rows") or 0)
        nrows = ti.get("n_rows") or len(ti.get("rows") or [])
        colvals = {i: tuple(grid.get((r, i), "") for r in range(hn, nrows)) for i in range(ncols)}
        paths = ["/".join(str(x) for x in (hp[i] if i < len(hp) else [])) for i in range(ncols)]
        columns_meta = []
        for i in range(ncols):
            dup = ""
            for j in range(i):
                if paths[j] and paths[j] == paths[i] and colvals[j] == colvals[i] \
                        and any(colvals[i]):
                    dup = j
                    break
            columns_meta.append({"col": i, "header_path": paths[i],
                                 "leaf": paths[i].split("/")[-1] if paths[i] else "",
                                 "duplicate_of": dup})
        out.append({"table_id": c.get("chunk_id"),
                    "caption": c.get("title") or "",
                    "section_path": c.get("section_path") or "",
                    "clause_titles": [],
                    "n_rows": nrows,
                    "n_cols": ncols,
                    "header_rows": hn,
                    "header_paths": hp,
                    "columns_meta": columns_meta,
                    "matrix_hint": matrix_grade_hint(grid, hn, nrows, ncols, hp)
                                   or matrix_hint(grid, hn, nrows, ncols, hp),
                    "subrow_hint": subrow_hint(grid, hn, nrows, ncols),
                    "item_row_hint": item_row_hint(grid, hn, nrows, ncols, hp),
                    "long_table_hint": long_table_hint(grid, hn, nrows, ncols, hp),
                    "bending_hint": bending_hint(hp, ncols),
                    "upper_limit_hint": upper_limit_hint(grid, hn, nrows),
                    "caption_grade": caption_grade(c.get("title") or ""),
                    "grid_text": gtext})
    return out


def parse_grid(text):
    return {(int(m.group(1)), int(m.group(2))): m.group(3).strip()
            for m in GRID_RE.finditer(text or "")}


def matrix_grade_hint(grid, hn, nrows, ncols, hp):
    """Element rows x grade columns -> matrix hint (row_axis=element column)."""
    def path(i):
        return "/".join(str(x) for x in (hp[i] if i < len(hp) else []))

    grade_cols = [i for i in range(ncols)
                  if any(k in path(i) for k in ("牌号", "钢级", "合金牌号"))]
    if len(grade_cols) < 3:
        return None
    elem_col = None
    for c in range(ncols):
        if c in grade_cols:
            continue
        vals = [grid.get((r, c), "").strip() for r in range(hn, nrows)]
        vals = [v for v in vals if v]
        if len([v for v in vals if re.match(r"^[A-Z][a-z]?$", v)]) >= 3:
            elem_col = c
            break
    if elem_col is None:
        return None
    levels = {str(c): (hp[c][-1] if c < len(hp) and hp[c] else "") for c in grade_cols}
    return {"orientation": "matrix", "row_axis_col": elem_col,
            "record_columns": grade_cols, "column_levels": levels}


def matrix_hint(grid, hn, nrows, ncols, hp):
    if ncols < 3 or ncols > 6:
        return None
    vals = [grid.get((r, 0), "").strip() for r in range(hn, nrows)]
    vals = [v for v in vals if v]
    if len(vals) < 3:
        return None
    elems = sum(1 for v in vals if re.match(r"^[A-Z][a-z]?$", v))
    if elems < max(3, int(0.6 * len(vals))):
        return None
    levels = {}
    for i in range(1, ncols):
        p = hp[i] if i < len(hp) else []
        levels[str(i)] = str(p[-1]) if p else ""
    return {"orientation": "matrix", "row_axis_col": 0,
            "record_columns": list(range(1, ncols)), "column_levels": levels}


def classify_format(tables, category):
    """Pick the table-format class used to select matching few-shots."""
    import collections
    if category_rules(category).get("heat_table"):
        return "heat"
    for t in tables:
        g = parse_grid(t.get("grid_text"))
        if not g:
            continue
        hr = min(r for (r, c) in g)
        cols = sorted(c for (r, c) in g if r == hr)
        labels = [g.get((hr, c), "") for c in cols]
        if sum(1 for l in labels if l in AXIS_LABELS) >= 2:
            return "side_by_side"
        if "热处理" in (t.get("caption") or ""):
            return "heat"
        cnt = collections.Counter(l for l in labels[1:] if l)
        if any(v >= 2 for v in cnt.values()):
            return "matrix"
        if len(cols) >= 12 and (t.get("n_rows") or 0) <= 6:
            return "wide"
    return "record"


def classify_format_model(base_url, model, tables, category):
    """Let the model judge the table format (falls back to rule-based on failure)."""
    schema = {"type": "object",
              "properties": {"format": {"enum": ["side_by_side", "matrix", "wide", "heat", "record"]}},
              "required": ["format"]}
    t = tables[0] if tables else {}
    grid = "\n".join((t.get("grid_text") or "").splitlines()[:16])
    msg = ("判断这张表格的格式，只输出 JSON。\n"
           "side_by_side=左右并列多张子表（表头重复出现“元素/项目”）；\n"
           "matrix=牌号在列头、元素/项目在行；\n"
           "wide=元素/项目在列、牌号或数据在行（列多行少）；\n"
           "heat=热处理工艺表（工序/温度/时间/冷却）；\n"
           "record=普通记录表（行是项目/牌号，列是取值）。\n"
           "类别: %s\n标题: %s\n表格:\n%s" % (category, t.get("caption") or "", grid))
    try:
        raw, _, _ = call(base_url, model, [{"role": "user", "content": msg}], schema, timeout=120)
        return json.loads(raw).get("format") or classify_format(tables, category), "model"
    except Exception:
        return classify_format(tables, category), "rule"


def call(base_url, model, messages, schema, timeout=1200):
    body = {"model": model, "messages": messages, "temperature": 0, "top_p": 0.8,
            "presence_penalty": 0, "max_tokens": 16384,
            "chat_template_kwargs": {"enable_thinking": False},
            "structured_outputs": {"json": schema}}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode("utf-8"))
    return d["choices"][0]["message"].get("content") or "", round(time.time() - t0, 1), d.get("usage") or {}


def parse_json(raw):
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        o = json.loads(raw)
        return o if isinstance(o, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
        i = raw.find("{")
        if i >= 0:
            try:
                o, _ = json.JSONDecoder().raw_decode(raw[i:])
                return o if isinstance(o, dict) else None
            except Exception:
                return None
    return None


_RULES_CACHE = None


def load_rules():
    global _RULES_CACHE
    if _RULES_CACHE is None:
        try:
            import yaml
            _RULES_CACHE = yaml.safe_load(open(os.path.join(
                ROOT, "s5_b1_tableplan", "config", "rules.yaml"), encoding="utf-8")) or {}
        except Exception:
            _RULES_CACHE = {}
    return _RULES_CACHE


def category_rules(category):
    base = dict((load_rules().get("category_requirements") or {}).get(category) or {})
    overlay_path = os.path.join(ROOT, "s5_b1_tableplan", "config", "category_requirements.json")
    try:
        with open(overlay_path, encoding="utf-8") as f:
            overlay = json.load(f).get(category) or {}
        base.update(overlay)
    except Exception:
        pass
    return base


def sanitize(plan, category):
    dropped, stripped = [], []
    if not isinstance(plan, dict):
        return plan, dropped, stripped
    keep = []
    for t in plan.get("tables") or []:
        if t.get("table_type") == "inspection_table" or t.get("schema") == "inspection_v1":
            _names = " ".join(str(c.get("name") or "")
                              for _b in (t.get("blocks") or [])
                              for c in (_b.get("columns") or []))
            _keep = category_rules(category).get("inspection_keep") or []
            if _keep and not any(k in _names for k in _keep):
                t.pop("schema", None)
                t.pop("fields", None)
            else:
                dropped.append(t.get("table_id"))
                continue
        if not category_rules(category).get("heat_table") and (
                t.get("schema") == "heat_treatment_v1" or t.get("heat_treatment")):
            for k in ("schema", "fields", "heat_treatment"):
                t.pop(k, None)
            stripped.append(t.get("table_id"))
        for b in t.get("blocks") or []:
            ax = b.get("row_axis") or {}
            if ax.get("role") == "item" and b.get("item_groups"):
                ax["role"] = "none"
                b["row_axis"] = ax
        keep.append(t)
    plan["tables"] = keep
    return plan, dropped, stripped


def normalize_columns_to_items(plan):
    """If the model expresses items via columns[].name, synthesize item_groups."""
    changed = []
    if not isinstance(plan, dict):
        return changed
    for t in plan.get("tables") or []:
        for b in t.get("blocks") or []:
            if b.get("item_groups"):
                continue
            cols = [c for c in (b.get("columns") or [])
                    if c.get("name") and c.get("role") in ("requirement", "value")]
            if not cols:
                continue
            b["item_groups"] = [{"name": c.get("name"), "unit": c.get("unit") or "",
                                 "value_operator": "", "cols": [c.get("col")]} for c in cols]
            b["record_columns"] = [c.get("col") for c in cols]
            changed.append(t.get("table_id"))
    return changed


def clean_item_name(name):
    s0 = str(name or "").strip()
    s0 = re.sub(r",\s*(MPa|%)?$", "", s0).strip()
    s0 = re.sub(r"\s*(MPa|%)\s*$", "", s0).strip()
    s0 = s0.replace("(0.2%偏移量)", "(Rp0.2)")
    return s0


def normalize_plan(plan, category):
    vocab = load_vocab(category)
    changed = []
    if not isinstance(plan, dict):
        return changed
    for t in plan.get("tables") or []:
        for b in t.get("blocks") or []:
            nm = b.get("item_name_map") or {}
            for it in b.get("item_groups") or []:
                orig = it.get("name")
                new = normalize_name(clean_item_name(orig), vocab)
                if new == orig:
                    try:
                        from vocab_service import norm_item as _vnorm
                        new = _vnorm(orig, category)
                    except Exception:
                        new = orig
                if new != orig:
                    it["name"] = new
                    nm[orig] = new
                    changed.append([orig, new])
            if nm:
                b["item_name_map"] = nm
            merged = {}
            for it in b.get("item_groups") or []:
                key = it.get("name") or ""
                if key in merged:
                    merged[key]["cols"] = list(dict.fromkeys(
                        (merged[key].get("cols") or []) + (it.get("cols") or [])))
                else:
                    merged[key] = it
            if merged:
                b["item_groups"] = list(merged.values())
    return changed


def drop_duplicate_columns(plan, tables):
    """Enforce S2 duplicate_of: expanded merged cells must not become two items."""
    dup = {}
    for t in tables or []:
        s = set()
        for c in t.get("columns_meta") or []:
            if c.get("duplicate_of") not in (None, ""):
                s.add(int(c.get("col")))
        dup[t.get("table_id")] = s
    dropped = []
    for t in (plan or {}).get("tables") or []:
        d = dup.get(t.get("table_id")) or set()
        if not d:
            continue
        for b in t.get("blocks") or []:
            items = []
            for it in b.get("item_groups") or []:
                cols = [c for c in (it.get("cols") or []) if int(c) not in d]
                if not cols:
                    dropped.append([t.get("table_id"), it.get("name")])
                    continue
                if cols != it.get("cols"):
                    it["cols"] = cols
                items.append(it)
            if items:
                b["item_groups"] = items
            if b.get("record_columns"):
                rc = [c for c in b["record_columns"] if int(c) not in d]
                if rc != b["record_columns"]:
                    b["record_columns"] = rc
    return dropped


def enforce_matrix(plan):
    """orientation=matrix: S6 must take the matrix path, not item_groups."""
    for t in (plan or {}).get("tables") or []:
        if t.get("orientation") != "matrix":
            continue
        for b in t.get("blocks") or []:
            b["item_groups"] = []
            ax = b.get("row_axis") or {}
            if ax.get("role") != "item" and ax.get("col") is None:
                b["row_axis"] = {"role": "item", "col": 0, "field": "项目名称"}


def fix_temperature_condition(plan, tables, category):
    pref_group = category_rules(category).get("condition_group_prefer") or ""
    if not pref_group:
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        tcols = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                 if "试验温度" in (c.get("header_path") or "")]
        pref = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                if "试验温度" in (c.get("header_path") or "")
                and pref_group in (c.get("header_path") or "")]
        if pref:
            tcols = pref
        if not tcols:
            continue
        for b in t.get("blocks") or []:
            items = b.get("item_groups") or []
            kept = [it for it in items if "试验温度" not in (it.get("name") or "")]
            if len(kept) != len(items):
                b["item_groups"] = kept
                n += 1
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for c in tcols:
                if c not in have:
                    conds.append({"col": c, "name": "试验温度"})
            b["condition_columns"] = conds
    return n


def upper_limit_hint(grid, hn, nrows):
    """Explicit table note: single values are upper/lower limits."""
    txt = " ".join(grid.get((r, c), "") for r in range(0, nrows) for c in range(0, 20))
    if not re.search(r"单个(数值|值)", txt):
        return None
    if re.search(r"单个(数值|值)[^。；]{0,20}(上限|最大)|单个值均为(上限|最大)", txt):
        return {"default_operator": "≤"}
    if re.search(r"单个(数值|值)[^。；]{0,20}(下限|最小)|单个值均为(下限|最小)", txt):
        return {"default_operator": "≥"}
    return None


def subrow_hint(grid, hn, nrows, ncols):
    """Left column holds S<=x mm sub-row labels, right column holds values."""
    for c in range(1, ncols - 1):
        labels = [grid.get((r, c), "") for r in range(hn, nrows)]
        n = sum(1 for v in labels
                if re.match(r"^\s*S\s*[≤<≥>]", str(v or "")) or ("mm" in str(v or "") and "S" in str(v or "")))
        if n < 2:
            continue
        vals = [grid.get((r, c + 1), "") for r in range(hn, nrows)]
        nums = sum(1 for v in vals if re.match(r"^\s*[≥≤<>]?\s*\d+(\.\d+)?", str(v or "")))
        if nums >= 2:
            return {"label_col": c, "value_col": c + 1}
    return None


def enforce_subrows(plan, tables):
    hints = {t.get("table_id"): t.get("subrow_hint") for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = hints.get(t.get("table_id"))
        if not h:
            continue
        lab, val = int(h["label_col"]), int(h["value_col"])
        for b in t.get("blocks") or []:
            for it in b.get("item_groups") or []:
                cols = [c for c in (it.get("cols") or []) if int(c) != lab]
                if cols and cols != it.get("cols"):
                    it["cols"] = cols
                    n += 1
            conds = b.get("condition_columns") or []
            if not any(int(c.get("col", -1)) == lab for c in conds):
                conds.append({"col": lab, "name": "尺寸厚度"})
            b["condition_columns"] = conds
    return n


def drop_wrong_hardness_cols(plan, tables, category):
    """布氏硬度 only HBW/HBS; 洛氏硬度 only HRC/HRB/HRA."""
    keys = tuple(category_rules(category).get("columns_deny") or [])
    if not keys:
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        bad = {int(c.get("col")) for c in (meta.get("columns_meta") or [])
               if any(k in (c.get("header_path") or "") for k in keys)}
        if not bad:
            has_name = any(any(k in (it.get("name") or "") for k in keys)
                           for tb in (plan or {}).get("tables") or []
                           for b in (tb.get("blocks") or [])
                           for it in (b.get("item_groups") or []))
            if not has_name:
                continue
        for b in t.get("blocks") or []:
            kept = []
            for it in b.get("item_groups") or []:
                nm = it.get("name") or ""
                if any(k in nm for k in keys):
                    n += 1
                    continue
                cols = [c for c in (it.get("cols") or []) if int(c) not in bad]
                if not cols:
                    n += 1
                    continue
                it["cols"] = cols
                kept.append(it)
            b["item_groups"] = kept
            if b.get("record_columns"):
                b["record_columns"] = [c for c in b["record_columns"] if int(c) not in bad]
    return n


def rename_conditions(plan, tables):
    """尺寸厚度 条件列若表头是毛坯尺寸 -> 试样毛坯尺寸（避免与厚度子行混淆）。"""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col")): (c.get("header_path") or "") for c in (meta.get("columns_meta") or [])}
        for b in t.get("blocks") or []:
            for cd in b.get("condition_columns") or []:
                try:
                    col = int(cd.get("col", -1))
                except Exception:
                    continue
                if cd.get("name") == "尺寸厚度" and "毛坯" in (paths.get(col) or ""):
                    cd["name"] = "试样毛坯尺寸"
                    n += 1
    return n


def enrich_header_temperature(plan, tables, category):
    """列头内嵌温度（如 KV2(0°C)、AKV(-40°C)）→ column_attrs(temperature)。

    通用事实提取，不按类别分支；类别要求写在 rules.yaml。
    """
    if category_rules(category).get("no_temperature_attrs"):
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col")): (c.get("header_path") or "") for c in (meta.get("columns_meta") or [])}
        for b in t.get("blocks") or []:
            attrs = b.get("column_attrs") or []
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in attrs}
            for it in b.get("item_groups") or []:
                for c in it.get("cols") or []:
                    c = int(c)
                    if (c, "temperature") in have:
                        continue
                    m = re.search(r"(-?\d+(?:\.\d+)?)\s*[°℃]\s*C?", paths.get(c) or "")
                    if not m:
                        continue
                    attrs.append({"col": c, "attr_kind": "temperature",
                                  "attr_value": m.group(1) + "°C"})
                    have.add((c, "temperature"))
                    n += 1
            if attrs:
                b["column_attrs"] = attrs
    return n


LEVEL_WORDS = ("质量等级", "验收等级", "等级", "级别")


def fix_axis_conditions(plan, tables=None):
    """N1/N2/N6: axis column must not be an item; level/dimension axis -> condition."""
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            ax = b.get("row_axis") or {}
            role = ax.get("role")
            col = ax.get("col")
            field = str(ax.get("field") or "")
            if role == "item" and col is not None:
                for it in b.get("item_groups") or []:
                    cols = [c for c in (it.get("cols") or []) if int(c) != int(col)]
                    if cols != it.get("cols"):
                        it["cols"] = cols
                        n += 1
                b["item_groups"] = [it for it in (b.get("item_groups") or []) if it.get("cols")]
            if role in ("dimension", "level") or any(k in field for k in LEVEL_WORDS):
                name = field if any(k in field for k in LEVEL_WORDS) else (
                    "尺寸厚度" if role == "dimension" else "质量等级")
                if name in ("", "项目名称", "材料牌号"):
                    name = "尺寸厚度" if role == "dimension" else "质量等级"
                conds = b.get("condition_columns") or []
                if col is not None and not any(int(c.get("col", -1)) == int(col) for c in conds):
                    conds.append({"col": int(col), "name": name})
                    n += 1
                b["condition_columns"] = conds
                b["row_axis"] = {"role": "none", "col": -1, "field": ""}
    # level/grade columns present in header but not mapped -> condition
    tmap = {t.get("table_id"): t for t in (tables or [])}
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        lv = [(int(c.get("col")), str(c.get("leaf") or ""))
              for c in (meta.get("columns_meta") or [])
              if any(k in str(c.get("leaf") or "") for k in ("级别", "等级"))]
        if not lv:
            continue
        for b in t.get("blocks") or []:
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for col, leaf in lv:
                if col not in have:
                    conds.append({"col": col, "name": leaf})
            b["condition_columns"] = conds
    return n


def normalize_structure_fields(plan):
    """N5/N7: condition name canonicalization + structural defaults."""
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            for k, dv in (("condition_columns", []), ("item_groups", []),
                          ("column_attrs", []), ("record_columns", []),
                          ("row_keys", []), ("unresolved", []), ("footnote_rows", [])):
                if b.get(k) is None:
                    b[k] = dv
                    n += 1
            for cd in b.get("condition_columns") or []:
                if cd.get("name") == "状态":
                    cd["name"] = "试样状态"
                    n += 1
            _seen, _uniq = set(), []
            for cd in b.get("condition_columns") or []:
                key = (int(cd.get("col", -1)), str(cd.get("name") or ""))
                if key in _seen:
                    continue
                _seen.add(key)
                _uniq.append(cd)
            b["condition_columns"] = _uniq
    return n


ITEM_WORDS = ("抗拉强度", "屈服", "伸长率", "收缩率", "弯曲", "硬度",
              "冲击", "延伸率", "断面", "持久", "蠕变")


def item_row_hint(grid, hn, nrows, ncols, hp):
    """First column holds item labels (强度/伸长率/…), other columns are conditions."""
    if ncols < 2 or ncols > 8:
        return None
    vals = [grid.get((r, 0), "").strip() for r in range(hn, nrows)]
    vals = [v for v in vals if v]
    if len(vals) < 2:
        return None
    hits = sum(1 for v in vals if any(w in v for w in ITEM_WORDS))
    if hits < 2:
        return None
    levels = {}
    for i in range(1, ncols):
        p = hp[i] if i < len(hp) else []
        levels[str(i)] = str(p[-1]) if p else ""
    return {"row_axis_col": 0, "record_columns": list(range(1, ncols)),
            "column_levels": levels}


def drop_generic_items(plan, category=""):
    """Axis is item but model named the item after the column (标准要求/数值/含量)."""
    generic = ("标准要求", "数值", "含量", "value", "项目")
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            ax = b.get("row_axis") or {}
            if ax.get("role") != "item":
                continue
            items = b.get("item_groups") or []
            if items and all((it.get("name") or "") in generic for it in items):
                if ax.get("role") == "item":
                    b["item_groups"] = []
                else:
                    for it in items:
                        it["name"] = category or "技术条件"
                n += 1
    return n


def enforce_item_rows(plan, tables):
    """item_row_hint: first column = item labels, other columns = conditions."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("item_row_hint")
        if not h:
            continue
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "item", "col": int(h["row_axis_col"]), "field": "项目名称"}
            b["record_columns"] = [int(c) for c in h["record_columns"]]
            b["item_groups"] = []
            attrs = [a for a in (b.get("column_attrs") or [])
                     if int(a.get("col", -1)) != int(h["row_axis_col"])]
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in attrs}
            for col, label in (h.get("column_levels") or {}).items():
                label = str(label or "").strip()
                if not label or re.match(r"^[≥≤<>]?\s*\d+(\.\d+)?([-~]\d+(\.\d+)?)?$", label) \
                        or label in ("提供数据", "-", "—"):
                    continue
                if "常温" in label or "室温" in label:
                    if (int(col), "temperature") not in have:
                        attrs.append({"col": int(col), "attr_kind": "temperature", "attr_value": "室温"})
                    continue
                m = re.search(r"(-?\d+(?:\.\d+)?)\s*[°℃]", label)
                if m and (int(col), "temperature") not in have:
                    attrs.append({"col": int(col), "attr_kind": "temperature",
                                  "attr_value": m.group(1) + "°C"})
                elif (int(col), "level") not in have:
                    attrs.append({"col": int(col), "attr_kind": "level", "attr_value": label})
            b["column_attrs"] = [a for a in attrs
                                 if not (a.get("attr_kind") == "level" and any(
                                     x.get("attr_kind") == "direction" and
                                     int(x.get("col", -1)) == int(a.get("col", -1))
                                     for x in attrs))]
            n += 1
    return n


def apply_record_filters(plan, category):
    """rules.exclude_values -> block.record_filters (S6 drops matching records)."""
    ex = category_rules(category).get("exclude_values") or {}
    if not ex:
        return 0
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            b["record_filters"] = {str(k): [str(x) for x in (v or [])] for k, v in ex.items()}
            n += 1
    return n


PERF_RE = re.compile(r"(R_?m|R_?p|R_?e|R_?p0|A\s*%?|Z\s*%?|KU|KV|HRC|HBW?|\u03c3|\u03b4|\u03c8)", re.I)
COND_WORDS = ("温度", "检验", "厚度", "方向", "状态", "级别", "组别")


def long_table_hint(grid, hn, nrows, ncols, hp):
    """Row = performance name, columns = conditions + value columns."""
    if ncols < 3 or ncols > 12:
        return None
    paths = ["/".join(str(x) for x in (hp[i] if i < len(hp) else [])) for i in range(ncols)]
    data_rows = list(range(hn, nrows))
    if len(data_rows) < 2:
        return None
    item_col = None
    best = 0
    for c in range(ncols):
        vals = [grid.get((r, c), "").strip() for r in data_rows]
        vals = [v for v in vals if v]
        if not vals:
            continue
        hits = sum(1 for v in vals if PERF_RE.search(v))
        if hits >= 2 and len(set(vals)) >= 2 and hits > best:
            item_col, best = c, hits
    if item_col is None:
        return None
    cond_cols, value_cols = [], []
    for c in range(ncols):
        if c == item_col:
            continue
        vals = [grid.get((r, c), "").strip() for r in data_rows]
        vals = [v for v in vals if v]
        if not vals:
            continue
        if any(w in paths[c] for w in COND_WORDS):
            cond_cols.append(c)
            continue
        nums = sum(1 for v in vals if re.match(r"^[<>\u2264\u2265\u00b1]?\s*\d", v)
                   or re.search(r"\d\s*[~-]\s*\d", v))
        if nums >= max(1, len(vals) * 0.4):
            value_cols.append(c)
    if not value_cols:
        return None
    levels = {}
    for c in value_cols:
        leaf = (hp[c][-1] if c < len(hp) and hp[c] else "")
        levels[str(c)] = str(leaf)
    return {"item_col": item_col, "record_columns": value_cols,
            "condition_cols": cond_cols, "column_levels": levels}


def enforce_long_table(plan, tables):
    """long_table_hint: matrix orientation with row_axis=item(performance column)."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("long_table_hint")
        if not h:
            continue
        t["orientation"] = "matrix"
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "item", "col": int(h["item_col"]), "field": "项目名称"}
            b["record_columns"] = [int(c) for c in h["record_columns"]]
            b["item_groups"] = []
            want = {int(c) for c in (h.get("condition_cols") or [])}
            conds = [c for c in (b.get("condition_columns") or [])
                     if int(c.get("col", -1)) in want]
            have = {int(c.get("col", -1)) for c in conds}
            for c in want:
                if c not in have:
                    conds.append({"col": c, "name": "试验温度" if any(
                        int(k) == c for k in (h.get("column_levels") or {})) else "条件"})
            for c in conds:
                for col, lb in (h.get("column_levels") or {}).items():
                    if int(col) == int(c.get("col", -1)) and "温度" in str(lb):
                        c["name"] = "试验温度"
            b["condition_columns"] = conds
            meta_t = tmap.get(t.get("table_id")) or {}
            nrows = int(meta_t.get("n_rows") or 0)
            hr = max([int(x) for x in (b.get("header_rows") or [0])] or [0])
            if nrows > hr + 1:
                b["data_rows"] = {"from": hr + 1, "to": nrows - 1}
            attrs = [a for a in (b.get("column_attrs") or [])
                     if not (a.get("attr_kind") == "level"
                             and any(k in str(a.get("attr_value") or "")
                                     for k in ("规定值", "纵向", "横向")))]
            havea = {(int(a.get("col", -1)), a.get("attr_kind")) for a in attrs}
            for col, label in (h.get("column_levels") or {}).items():
                label = str(label or "")
                if "纵向" in label and (int(col), "direction") not in havea:
                    attrs.append({"col": int(col), "attr_kind": "direction", "attr_value": "纵向"})
                elif "横向" in label and (int(col), "direction") not in havea:
                    attrs.append({"col": int(col), "attr_kind": "direction", "attr_value": "横向"})
                elif label and (int(col), "level") not in havea:
                    attrs.append({"col": int(col), "attr_kind": "level", "attr_value": label})
            b["column_attrs"] = [a for a in attrs
                                 if not (a.get("attr_kind") == "level" and any(
                                     x.get("attr_kind") == "direction" and
                                     int(x.get("col", -1)) == int(a.get("col", -1))
                                     for x in attrs))]
            n += 1
    return n


def bending_hint(hp, ncols):
    paths = ["/".join(str(x) for x in (hp[i] if i < len(hp) else [])) for i in range(ncols)]
    grade_col = next((i for i, p in enumerate(paths) if any(k in p for k in ("牌号", "钢号", "型号"))), None)
    bend_col = next((i for i, p in enumerate(paths) if any(k in p for k in ("弯曲", "180°", "角度"))), None)
    if grade_col is None or bend_col is None or grade_col == bend_col:
        return None
    leaf = (hp[bend_col][-1] if bend_col < len(hp) and hp[bend_col] else "")
    return {"grade_col": grade_col, "bend_col": bend_col, "name": str(leaf)}


def enforce_bending(plan, tables, category=""):
    if category != "弯曲":
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("bending_hint")
        if not h:
            continue
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "grade", "col": int(h["grade_col"]), "field": "材料牌号"}
            b["record_columns"] = [int(h["bend_col"])]
            b["item_groups"] = [{"name": h["name"] or "弯曲", "cols": [int(h["bend_col"])]}]
            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) != int(h["bend_col"])
                                 and not (a.get("attr_kind") == "temperature"
                                          and int(a.get("col", -1)) == int(h["bend_col"]))]
            conds = b.get("condition_columns") or []
            for cd in conds:
                cd["name"] = cd.get("name") or "条件"
            b["condition_columns"] = conds
            n += 1
    return n


def filter_category_columns(plan, tables, category):
    """N17/N17b: temperature scope + required column keywords (rules-driven)."""
    cr = category_rules(category)
    scope = cr.get("temperature_scope") or {}
    req = tuple(cr.get("required_column_keywords") or [])
    if not scope and not req:
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    dropped_tables = []
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col")): (c.get("header_path") or "") for c in (meta.get("columns_meta") or [])}
        drop = set()
        _grid = parse_grid(meta.get("grid_text") or "")
        _starts = [int((b.get("data_rows") or {}).get("from", 3))
                   for b in (t.get("blocks") or [])]
        _dstart = min(_starts) if _starts else 3
        _col_temp = {}
        for c in paths:
            for r in range(0, max(1, min(_dstart, 6))):
                v = _grid.get((r, c), "")
                mm = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:°C|℃)", v)
                if mm:
                    _col_temp[c] = float(mm.group(1))
                    break
                if "室温" in v or "常温" in v:
                    _col_temp[c] = 25.0
                    break
        for c, p in paths.items():
            my = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:°C|℃)", p)
            room = ("室温" in p or "常温" in p)
            temp = _col_temp.get(c)
            if temp is None:
                temp = float(my.group(1)) if my else (25.0 if room else None)
            if temp is None:
                continue
            if scope.get("min") is not None and temp < float(scope["min"]):
                drop.add(c)
            if scope.get("max") is not None and temp > float(scope["max"]):
                drop.add(c)
        keep = False
        for b in t.get("blocks") or []:
            items = []
            for it in b.get("item_groups") or []:
                cols = [c for c in (it.get("cols") or []) if int(c) not in drop]
                if cols:
                    it["cols"] = cols
                    items.append(it)
            b["item_groups"] = items
            b["record_columns"] = [c for c in (b.get("record_columns") or []) if int(c) not in drop]
            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) not in drop]
            for it in items:
                for c in it.get("cols") or []:
                    label = paths.get(int(c), "") + " " + str(it.get("name") or "")
                    if not req or any(k in label for k in req):
                        keep = True
            if b.get("record_columns") and not req:
                keep = True
            if drop:
                n += 1
        if req and not keep:
            dropped_tables.append(t.get("table_id"))
    if dropped_tables:
        plan["tables"] = [t for t in (plan or {}).get("tables") or []
                          if t.get("table_id") not in set(dropped_tables)]
        for _tid in dropped_tables:
            plan.setdefault("gaps", []).append(
                {"table_id": _tid,
                 "reason": "未识别到%s列（候选词：%s）" % (category, "/".join(req))})
        n += len(dropped_tables)
    return n


def state_column_conditions(plan, tables):
    """N22: 状态/供应状态列 -> condition（区分不同热处理状态表）."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        scols = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                 if any(k in (c.get("leaf") or "") for k in ("状态", "供应状态", "热处理状态"))]
        if not scols:
            continue
        for b in t.get("blocks") or []:
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for c in scols:
                if c not in have:
                    conds.append({"col": c, "name": "试样状态"})
            b["condition_columns"] = conds
            n += 1
    return n


def enforce_upper_limit(plan, tables, default_op=""):
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("upper_limit_hint")
        op = (h or {}).get("default_operator") or default_op
        if not op:
            continue
        for b in t.get("blocks") or []:
            b["default_operator"] = op
            n += 1
    return n


def enforce_bending_struct(plan, tables, category):
    """弯曲: 角度列表头含"°"且该列值形如 D=2a/合格 -> 牌号行轴 + 角度列值。"""
    if category != "弯曲":
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col", -1)): str(c.get("header_path") or "")
                 for c in (meta.get("columns_meta") or [])}
        grid = parse_grid(meta.get("grid_text") or "")
        if not grid or not paths:
            continue
        grade_col = next((i for i, p in paths.items()
                          if any(k in p for k in ("牌号", "钢号", "型号"))), 0)
        best = None
        for c, leaf in paths.items():
            if "°" not in leaf and "circ" not in leaf.lower():
                continue
            vals = [grid.get((r, c), "") for r in range(0, max(r for (r, _) in grid) + 1)]
            if any(re.match(r"^D\s*=\s*\d+\s*a$", str(v).strip(), re.I) or "合格" in str(v) for v in vals):
                best = c
                break
        if best is None:
            continue
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "grade", "col": int(grade_col), "field": "材料牌号"}
            b["record_columns"] = [int(best)]
            b["item_groups"] = [{"name": str(paths.get(best, "弯曲").split("/")[-1]),
                                 "cols": [int(best)]}]
            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) != int(best)]
        n += 1
    return n


GRADE_RE = re.compile(r"^\d{2,4}[A-Za-z]{0,3}$|^[A-Z]{2,5}[- ]?\d")
TEMP_RE = re.compile(r"^(室温|常温|低温|-?\d+(?:\.\d+)?\s*(?:°C|℃))$")
THICK_RE = re.compile(r"(\d+\s*mm|^[<>≤≥].*mm|厚度)")
ANALYSIS_RE = re.compile(r"(熔炼|成品|分析)")


def caption_grade(caption):
    """Extract grade token from caption like '表 5-1 304/304H 锻件的力学性能'."""
    text = re.sub(r"^\s*表\s*[\w.．\-—]+\s*", "", str(caption or ""))
    m = re.search(r"(?<![\d.])(\d{2,4}[A-Za-z]{0,3}(?:/\d{2,4}[A-Za-z]{0,3})*)(?![\d.])", text)
    return m.group(1) if m else ""


def matrix_column_attrs(plan, tables):
    """Derive per-column attrs (grade/temperature/thickness/analysis) from header paths."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col", -1)): str(c.get("header_path") or "")
                 for c in (meta.get("columns_meta") or [])}
        if not paths:
            continue
        for b in t.get("blocks") or []:
            cols = set(int(c) for c in (b.get("record_columns") or []))
            for it in b.get("item_groups") or []:
                cols.update(int(c) for c in (it.get("cols") or []))
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in (b.get("column_attrs") or [])}
            for c in cols:
                levels = [x for x in paths.get(c, "").split("/") if x]
                for lv in levels:
                    lv = lv.strip()
                    if not lv:
                        continue
                    if GRADE_RE.match(lv) and not THICK_RE.search(lv) and (c, "grade") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "grade", "attr_value": lv})
                        have.add((c, "grade"))
                        n += 1
                    elif TEMP_RE.match(lv) and (c, "temperature") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "temperature", "attr_value": lv})
                        have.add((c, "temperature"))
                        n += 1
                    elif THICK_RE.search(lv) and lv not in ("截面厚度",) and (c, "thickness") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "thickness", "attr_value": lv})
                        have.add((c, "thickness"))
                        n += 1
                    elif ANALYSIS_RE.search(lv) and (c, "analysis") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "analysis", "attr_value": lv})
                        have.add((c, "analysis"))
                        n += 1
    return n


def drop_condition_overlap(plan):
    """Condition columns must not overlap record/item columns (they read row cells)."""
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            rec = set(int(c) for c in (b.get("record_columns") or []))
            for it in b.get("item_groups") or []:
                rec.update(int(c) for c in (it.get("cols") or []))
            conds = b.get("condition_columns") or []
            keep = [c for c in conds if int(c.get("col", -1)) not in rec]
            if len(keep) != len(conds):
                n += len(conds) - len(keep)
                b["condition_columns"] = keep
    return n


def fix_matrix_axis(plan, tables):
    """Row-wise performance tables: force axis=item on the leading label column."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col", -1)): str(c.get("header_path") or "")
                 for c in (meta.get("columns_meta") or [])}
        head0 = paths.get(0, "")
        if not re.search(r"(性能|元素|项目|试验项目)", head0):
            continue
        for b in t.get("blocks") or []:
            if (b.get("row_axis") or {}).get("role") in (None, "", "none"):
                b["row_axis"] = {"role": "item", "col": 0, "field": "项目名称"}
                b["item_groups"] = []
                n += 1
    return n


def fix_continuation_rows(plan, tables):
    """Header-less continuation tables: data starts at row 0."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        if int(meta.get("header_rows") or 0) != 0:
            continue
        nrows = int(meta.get("n_rows") or 0)
        for b in t.get("blocks") or []:
            b["data_rows"] = {"from": 0, "to": max(0, nrows - 1)}
            n += 1
    return n


def fix_data_rows(plan, tables):
    """data_rows must not start inside header rows."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        hn = int(meta.get("header_rows") or 0)
        nrows = int(meta.get("n_rows") or 0)
        for b in t.get("blocks") or []:
            dr = b.get("data_rows") or {}
            try:
                frm = int(dr.get("from", hn))
            except Exception:
                frm = hn
            try:
                to = int(dr.get("to", nrows - 1))
            except Exception:
                to = nrows - 1
            new_from = max(frm, hn)
            new_to = min(to, max(hn, nrows - 1))
            if new_from != frm or new_to != to:
                b["data_rows"] = {"from": new_from, "to": new_to}
                n += 1
    return n


def dedupe_blocks(plan):
    n = 0
    for t in (plan or {}).get("tables") or []:
        seen, keep = set(), []
        for b in t.get("blocks") or []:
            sig = json.dumps({k: b.get(k) for k in
                              ("row_axis", "record_columns", "item_groups",
                               "condition_columns", "data_rows")},
                             ensure_ascii=False, sort_keys=True)
            if sig in seen:
                n += 1
                continue
            seen.add(sig)
            keep.append(b)
        t["blocks"] = keep
    return n


def drop_value_like_conditions(plan, tables):
    """Conditions read row cells; a condition column whose cells are values is a record column."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        grid = parse_grid(meta.get("grid_text") or "")
        if not grid:
            continue
        for b in t.get("blocks") or []:
            dr = b.get("data_rows") or {}
            try:
                frm = int(dr.get("from", 0))
                to = int(dr.get("to", 0))
            except Exception:
                continue
            rows = range(frm, to + 1)
            keep = []
            for cd in b.get("condition_columns") or []:
                c = int(cd.get("col", -1))
                vals = [grid.get((r, c), "") for r in rows]
                vals = [v for v in vals if str(v).strip()]
                nums = sum(1 for v in vals if re.match(r"^[<>≤≥±~～]?\s*\d", str(v).strip()))
                if vals and nums >= max(1, len(vals) // 2):
                    n += 1
                    continue
                keep.append(cd)
            b["condition_columns"] = keep
    return n


def inherit_continuation_attrs(plan, tables):
    """Header-less continuation table inherits column attrs from the previous same-width table."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    prev = None
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        hn = int(meta.get("header_rows") or 0)
        ncols = int(meta.get("n_cols") or 0)
        if hn > 0:
            prev = (ncols, t)
            continue
        if not prev or prev[0] != ncols:
            continue
        src = {}
        for b in prev[1].get("blocks") or []:
            for a in b.get("column_attrs") or []:
                src[(int(a.get("col", -1)), a.get("attr_kind"))] = a.get("attr_value")
        for b in t.get("blocks") or []:
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in (b.get("column_attrs") or [])}
            for (c, kind), val in src.items():
                if (c, kind) not in have:
                    b.setdefault("column_attrs", []).append(
                        {"col": c, "attr_kind": kind, "attr_value": val})
                    n += 1
    return n


def apply_caption_grade(plan, tables):
    """No grade column/attr: use grade token from the table caption."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        grade = str(meta.get("caption_grade") or "").strip()
        if not grade:
            continue
        for b in t.get("blocks") or []:
            has_grade = (b.get("row_axis") or {}).get("role") == "grade" or any(
                a.get("attr_kind") == "grade" for a in (b.get("column_attrs") or []))
            if not has_grade and not b.get("default_grade"):
                b["default_grade"] = grade
                n += 1
    return n


def dedupe_tables(plan):
    seen, uniq = set(), []
    if not isinstance(plan, dict):
        return
    for t in plan.get("tables") or []:
        tid = t.get("table_id")
        if tid in seen:
            continue
        seen.add(tid)
        uniq.append(t)
    plan["tables"] = uniq


def fix_side_by_side(plan, tables):
    """Split side-by-side sub-tables, only when a block has duplicate/overlapping items."""
    grids = {t["table_id"]: parse_grid(t.get("grid_text")) for t in tables}
    fixed = []
    if not isinstance(plan, dict):
        return fixed
    for t in plan.get("tables") or []:
        g = grids.get(t.get("table_id")) or {}
        blocks, changed = [], False
        for b in t.get("blocks") or []:
            groups = b.get("item_groups") or []
            names = [x.get("name") for x in groups]
            gcols = [c for x in groups for c in (x.get("cols") or [])]
            bad = (len(names) != len(set(names))) or (len(gcols) != len(set(gcols))) or not groups
            if not bad:
                blocks.append(b)
                continue
            hr = (b.get("header_rows") or [0])[0]
            cols = sorted({c for (r, c) in g if r == hr})
            axes = [c for c in cols if g.get((hr, c)) in AXIS_LABELS]
            if len(axes) < 2:
                blocks.append(b)
                continue
            changed = True
            axes.sort()
            for i, a in enumerate(axes):
                end = axes[i + 1] if i + 1 < len(axes) else max(cols) + 1
                grp = [c for c in range(a, end) if c in cols]
                rec = [c for c in grp if c != a]
                nb = dict(b)
                nb["row_axis"] = {"role": "item", "col": a, "field": "项目名称"}
                nb["record_columns"] = rec
                nb["item_groups"] = []
                nb["column_attrs"] = []
                nb["columns"] = ([{"col": a, "role": "item", "field": "项目名称",
                                   "name": g.get((hr, a), ""), "unit": ""}] +
                                 [{"col": c, "role": "value", "field": "标准要求",
                                   "name": "", "unit": ""} for c in rec])
                nb["condition_columns"] = ([{"col": c, "name": "分析类型"} for c in rec]
                                           if all(any(k in g.get((hr, c), "") for k in ("熔炼", "成品", "分析"))
                                                  for c in rec) else [])
                nb["unresolved"] = ["auto_side_by_side_split"]
                blocks.append(nb)
        if changed:
            seen, dedup = set(), []
            for nb in blocks:
                key = (nb["row_axis"]["col"], tuple(nb["record_columns"]),
                       nb["data_rows"].get("from"), nb["data_rows"].get("to"))
                if key in seen:
                    continue
                seen.add(key)
                dedup.append(nb)
            t["blocks"] = dedup
            t["orientation"] = "wide"
            fixed.append(t.get("table_id"))
    return fixed


def add_analysis_conditions(plan, tables):
    """If a header row carries 熔炼/成品 analysis labels, expose them as condition_columns."""
    grids = {t["table_id"]: parse_grid(t.get("grid_text")) for t in tables}
    added = []
    if not isinstance(plan, dict):
        return added
    for t in plan.get("tables") or []:
        g = grids.get(t.get("table_id")) or {}
        for b in t.get("blocks") or []:
            if b.get("condition_columns"):
                continue
            hr = (b.get("header_rows") or [0])[0]
            cols = b.get("record_columns") or []
            cells = {c: g.get((hr, c), "") for c in cols}
            if any(("熔炼" in v or "成品" in v or "分析" in v) for v in cells.values()):
                b["condition_columns"] = [{"col": c, "name": "分析类型"} for c in cols]
                added.append(t.get("table_id"))
    return added


def check(plan, table_ids, category):
    errs = []
    if not isinstance(plan, dict):
        return ["NOT_JSON"]
    if plan.get("contract_version") != "b1_extended_tableplan_v1":
        errs.append("CONTRACT_VERSION")
    if plan.get("category") != category:
        errs.append("CATEGORY_MISMATCH")
    for t in plan.get("tables") or []:
        tid = t.get("table_id")
        if tid not in table_ids:
            errs.append("TABLE_ID_MISSING:%s" % tid)
        blocks = t.get("blocks") or []
        if not blocks:
            errs.append("NO_BLOCKS:%s" % tid)
        for j, b in enumerate(blocks):
            if not b.get("record_columns"):
                errs.append("NO_RECORD_COLUMNS:%s[%d]" % (tid, j))
            dr = b.get("data_rows") or {}
            if not (isinstance(dr.get("from"), int) and isinstance(dr.get("to"), int)
                    and dr["from"] <= dr["to"]):
                errs.append("BAD_DATA_ROWS:%s[%d]" % (tid, j))
            groups = b.get("item_groups") or []
            axis_role = (b.get("row_axis") or {}).get("role")
            if not groups and t.get("schema") != "heat_treatment_v1" and axis_role != "item":
                errs.append("EMPTY_ITEM_GROUPS:%s[%d]" % (tid, j))
            names = [x.get("name") for x in groups]
            if len(names) != len(set(names)):
                errs.append("DUPLICATE_ITEM:%s[%d]" % (tid, j))
            cols = [c for x in groups for c in (x.get("cols") or [])]
            if len(cols) != len(set(cols)):
                errs.append("ITEM_COLS_OVERLAP:%s[%d]" % (tid, j))
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--category", required=True)
    ap.add_argument("--index", default=os.path.join(REPO, "V2/data/b1_183_index"))
    ap.add_argument("--s4", default="")
    ap.add_argument("--table-types", default="", help="precomputed global table-type cache (json)")
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--out", default="")
    ap.add_argument("--repair", type=int, default=0,
                    help="1=validation failure triggers one repair call")
    a = ap.parse_args()

    t0 = time.time()
    doc = json.load(open(os.path.join(a.index, a.doc, "structure_chunks.json"), encoding="utf-8"))
    chunks = doc.get("chunks") or []
    meta = doc.get("doc_meta") or {}
    tables = build_tables(chunks)
    # model-based table type classification (P1-P13); reuse global cache when given
    try:
        _cls = {}
        if a.table_types and os.path.exists(a.table_types):
            _cls = json.load(open(a.table_types, encoding="utf-8")) or {}
        else:
            from type_classify import classify_tables
            _cls = classify_tables(a.base_url, a.model, a.category, tables)
        _kept = []
        for _t in tables:
            _c = _cls.get(_t["table_id"]) or {}
            _t["table_type_guess"] = _c.get("type") or ""
            _t["table_role_guess"] = _c.get("role") or "data"
            _kept.append(_t)
        tables = _kept
    except Exception:
        pass

    # model-based variant routing (category variants); falls back to base rules
    _route = None
    _variant_text = ""
    try:
        import yaml
        from variant_router import route as _vroute
        _vcfg = yaml.safe_load(open(os.path.join(ROOT, "s5_b1_tableplan", "config", "variants.yaml"),
                                    encoding="utf-8")) or {}
        _vars = _vcfg.get(a.category) or []
        if _vars and tables:
            _route = _vroute(a.base_url, a.model, a.category, tables[0].get("grid_text") or "", _vars)
            _vid = (_route or {}).get("variant_id")
            if _vid:
                _v = next((x for x in _vars if x.get("id") == _vid), None)
                if _v:
                    _variant_text = _v.get("description") or ""
                    _ex = os.path.join(ROOT, "s5_b1_tableplan", _v.get("example") or "")
                    if os.path.exists(_ex):
                        _variant_text += "\n[变体示例]\n" + open(_ex, encoding="utf-8").read()[:4000]
    except Exception:
        _route = None

    s4_ev = []
    if a.s4 and os.path.exists(a.s4):
        s4 = json.load(open(a.s4, encoding="utf-8"))
        pred = s4.get("pred") or s4
        s4_ev = [e.get("chunk_id") for e in pred.get("evidence") or []
                 if (e.get("role") or "data") == "data"
                 and str(e.get("chunk_id") or "").startswith("TBL_")]
    s4_notes = ""
    if a.s4 and os.path.exists(a.s4):
        # B1 only sees tables that S4 produced as data for this category
        tables = [t for t in tables if t["table_id"] in set(s4_ev)]
        try:
            _by = {c.get("chunk_id"): c for c in chunks}
            _notes = []
            _s4raw = json.load(open(a.s4, encoding="utf-8"))
            _p = _s4raw.get("pred") or _s4raw
            for e in _p.get("evidence") or []:
                if (e.get("role") or "data") == "supplement" and str(e.get("chunk_id", "")).startswith("SEC_"):
                    ch = _by.get(e.get("chunk_id")) or {}
                    if ch.get("text"):
                        _notes.append(str(ch.get("text")))
            s4_notes = " ".join(_notes)[:4000]
        except Exception:
            s4_notes = ""

    try:
        from vocab_service import items_for as _items_for
        item_vocab = [{"name": x["name"], "aliases": x["aliases"][:6], "unit": x["unit"]}
                      for x in _items_for(a.category)]
    except Exception:
        item_vocab = [{"name": n, "aliases": [], "unit": ""}
                      for n in (load_vocab(a.category) or [])]
    payload = {"category": a.category,
               "document_meta": {"doc_id": a.doc, "title": meta.get("title") or doc.get("title") or "",
                                 "standard_no": str(meta.get("标准编号") or doc.get("standard_no") or "")},
               "item_vocab": item_vocab[:40],
               "s4_evidence": s4_ev,
               "s4_notes": s4_notes,
               "tables": tables}

    prompt = open(os.path.join(ROOT, "s5_b1_tableplan", "prompt.md"), encoding="utf-8").read()
    _core = os.path.join(ROOT, "s5_b1_tableplan", "config", "prompt_core.md")
    if os.path.exists(_core):
        prompt += "\n\n" + open(_core, encoding="utf-8").read()
    _fields = os.path.join(ROOT, "s5_b1_tableplan", "config", "plan_fields.md")
    if os.path.exists(_fields):
        prompt += "\n\n" + open(_fields, encoding="utf-8").read()
    for sec in ("header_map.md", "decision_flow.md"):
        p = os.path.join(ROOT, "s5_b1_tableplan", "prompt_sections", sec)
        if os.path.exists(p):
            prompt += "\n\n" + open(p, encoding="utf-8").read()
    cr = os.path.join(ROOT, "s5_b1_tableplan", "prompt_sections", "category_rules.md")
    if os.path.exists(cr):
        parts = open(cr, encoding="utf-8").read().split("\n## ")
        snippet = next((x for x in parts if x.startswith(a.category)), "")
        if not snippet:
            snippet = next((x for x in parts if x.startswith("默认")), "")
        prompt += "\n\n[本类别指令]\n## " + snippet
    try:
        import yaml
        _cfg = yaml.safe_load(open(os.path.join(ROOT, "s5_b1_tableplan", "config", "rules.yaml"),
                                   encoding="utf-8")) or {}
        _req = (_cfg.get("category_requirements") or {}).get(a.category) or {}
        if _req:
            prompt += "\n\n[本类别硬要求]\n" + json.dumps(_req, ensure_ascii=False)
    except Exception:
        pass
    _ty = ""
    for _t in tables:
        _ty = _t.get("table_type_guess") or ""
        if _ty:
            break
    if _ty:
        _p = os.path.join(ROOT, "s5_b1_tableplan", "examples_bank", _ty + ".jsonl")
        if os.path.exists(_p):
            _line = open(_p, encoding="utf-8-sig").readline().strip().lstrip("\ufeff")
            if _line:
                _x = json.loads(_line)
                prompt += "\n\n[同类型示例 grid]\n" + (_x.get("grid_text") or "")[:3000]
                prompt += "\n[同类型示例 plan]\n" + json.dumps(_x.get("plan") or {}, ensure_ascii=False)[:4000]
    if any(t.get("matrix_hint") for t in tables):
        _p = os.path.join(ROOT, "s5_b1_tableplan", "examples_bank", "matrix_element_rows.jsonl")
        if os.path.exists(_p):
            _line = open(_p, encoding="utf-8-sig").readline().strip().lstrip("\ufeff")
            if _line:
                _x = json.loads(_line)
                prompt += "\n\n[矩阵示例 grid]\n" + (_x.get("grid_text") or "")[:2500]
                prompt += "\n[矩阵示例 plan]\n" + json.dumps(_x.get("plan") or {}, ensure_ascii=False)[:3500]
    if _variant_text:
        prompt += "\n\n[本类别变体]\n" + _variant_text
    preamble = open(os.path.join(ROOT, "_shared", "system_preamble.md"), encoding="utf-8").read()
    schema = json.load(open(os.path.join(ROOT, "s5_b1_tableplan", "schema.json"), encoding="utf-8"))
    examples = [json.loads(l) for l in open(os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl"),
                                            encoding="utf-8") if l.strip()]
    fmt, fmt_src = "auto", "single-call"
    picked = examples

    msgs = [{"role": "system", "content": preamble.strip() + "\n\n" + prompt.strip()}]
    for i, ex in enumerate(picked):
        msgs.append({"role": "user", "content": "示例 %d（格式：%s）：\n%s" % (
            i + 1, ex.get("format") or "record", json.dumps(ex["input"], ensure_ascii=False))})
        msgs.append({"role": "assistant", "content": json.dumps(ex["expected"], ensure_ascii=False)})
    msgs.append({"role": "user", "content": json.dumps(payload, ensure_ascii=False)})

    batch_chars = int(os.environ.get("B1_BATCH_CHARS", "50000"))
    batch_tables = int(os.environ.get("B1_BATCH_TABLES", "8"))

    def _split_groups(tabs):
        groups, cur, acc = [], [], 0
        for t in tabs:
            n = len(t.get("grid_text") or "")
            if cur and (acc + n > batch_chars or len(cur) >= batch_tables):
                groups.append(cur)
                cur, acc = [], 0
            cur.append(t)
            acc += n
        if cur:
            groups.append(cur)
        return groups

    groups = _split_groups(tables)
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    call_sec = 0.0
    if len(groups) <= 1:
        raw, call_sec, usage = call(a.base_url, a.model, msgs, schema)
        plan = parse_json(raw)
        if not isinstance(plan, dict):
            plan = {}
        plan, dropped, stripped = sanitize(plan, a.category)
    else:
        fmt_src = "batched-%d" % len(groups)
        ex_keep = msgs[1:-1][:4]
        merged = {"contract_version": "b1_extended_tableplan_v1",
                  "category": a.category, "header_map": [], "checks": {},
                  "tables": [], "gaps": []}
        dropped, stripped = [], []
        raw = ""
        for g in groups:
            p2 = dict(payload)
            p2["tables"] = g
            gids = {t["table_id"] for t in g}
            p2["s4_evidence"] = [x for x in payload.get("s4_evidence") or [] if x in gids]
            m2 = [msgs[0]] + ex_keep + [{"role": "user",
                                         "content": json.dumps(p2, ensure_ascii=False)}]
            r_i, s_i, u_i = call(a.base_url, a.model, m2, schema)
            call_sec += s_i
            for k in usage:
                usage[k] += int((u_i or {}).get(k) or 0)
            pi = parse_json(r_i) or {}
            pi, d_i, s_i2 = sanitize(pi, a.category)
            dropped += d_i
            stripped += s_i2
            merged["tables"] += pi.get("tables") or []
            merged["header_map"] += pi.get("header_map") or []
            merged["gaps"] += pi.get("gaps") or []
            for k, v in (pi.get("checks") or {}).items():
                merged["checks"][k] = bool(merged["checks"].get(k, True) and v)
        plan = merged
    dup_dropped = drop_duplicate_columns(plan, tables)
    names_norm = normalize_plan(plan, a.category)

    normalize_columns_to_items(plan)
    side_fixed = fix_side_by_side(plan, tables)
    dedupe_tables(plan)
    enforce_matrix(plan)
    enforce_item_rows(plan, tables)
    enforce_long_table(plan, tables)
    enforce_bending_struct(plan, tables, a.category)
    fix_matrix_axis(plan, tables)
    drop_condition_overlap(plan)
    matrix_column_attrs(plan, tables)
    fix_continuation_rows(plan, tables)
    fix_data_rows(plan, tables)
    dedupe_blocks(plan)
    drop_value_like_conditions(plan, tables)
    inherit_continuation_attrs(plan, tables)
    apply_caption_grade(plan, tables)
    _glob_op = ""
    if a.category == "化学成分" and re.search(r"单个(数值|值)", s4_notes):
        if re.search(r"单个(数值|值)[^。；]{0,20}(上限|最大)", s4_notes):
            _glob_op = "≤"
        elif re.search(r"单个(数值|值)[^。；]{0,20}(下限|最小)", s4_notes):
            _glob_op = "≥"
    enforce_upper_limit(plan, tables, _glob_op)
    filter_category_columns(plan, tables, a.category)
    state_column_conditions(plan, tables)
    enforce_subrows(plan, tables)
    fix_axis_conditions(plan, tables)
    drop_generic_items(plan, a.category)
    normalize_structure_fields(plan)
    apply_record_filters(plan, a.category)
    enrich_header_temperature(plan, tables, a.category)
    drop_wrong_hardness_cols(plan, tables, a.category)
    rename_conditions(plan, tables)
    fix_temperature_condition(plan, tables, a.category)
    model_had_conds = any((b.get("condition_columns")
                           for t in plan.get("tables") or []
                           for b in t.get("blocks") or []))
    conds_added = add_analysis_conditions(plan, tables)
    table_ids = {t["table_id"] for t in tables}
    errs = check(plan, table_ids, a.category)
    repair = []
    if errs and getattr(a, "repair", 0):
        fix = list(msgs) + [{"role": "assistant", "content": raw},
                            {"role": "user", "content": "上次输出有误：" + "; ".join(errs[:8]) +
                             "。只修正这些错误，重新输出完整 JSON。"}]
        raw2, sec2, usage2 = call(a.base_url, a.model, fix, schema)
        call_sec += sec2
        plan = parse_json(raw2)
        plan, dropped, stripped = sanitize(plan, a.category)
        dup_dropped += drop_duplicate_columns(plan, tables)
        names_norm += normalize_plan(plan, a.category)

        normalize_columns_to_items(plan)
        side_fixed += fix_side_by_side(plan, tables)
        dedupe_tables(plan)
        enforce_matrix(plan)
        enforce_item_rows(plan, tables)
        enforce_long_table(plan, tables)
        enforce_bending_struct(plan, tables, a.category)
        fix_matrix_axis(plan, tables)
        drop_condition_overlap(plan)
        matrix_column_attrs(plan, tables)
        fix_continuation_rows(plan, tables)
        fix_data_rows(plan, tables)
        dedupe_blocks(plan)
        drop_value_like_conditions(plan, tables)
        inherit_continuation_attrs(plan, tables)
        apply_caption_grade(plan, tables)
        _glob_op = ""
        if a.category == "化学成分" and re.search(r"单个(数值|值)", s4_notes):
            if re.search(r"单个(数值|值)[^。；]{0,20}(上限|最大)", s4_notes):
                _glob_op = "≤"
            elif re.search(r"单个(数值|值)[^。；]{0,20}(下限|最小)", s4_notes):
                _glob_op = "≥"
        enforce_upper_limit(plan, tables, _glob_op)
        filter_category_columns(plan, tables, a.category)
        state_column_conditions(plan, tables)
        enforce_subrows(plan, tables)
        fix_axis_conditions(plan, tables)
        drop_generic_items(plan, a.category)
        normalize_structure_fields(plan)
        apply_record_filters(plan, a.category)
        enrich_header_temperature(plan, tables, a.category)
        drop_wrong_hardness_cols(plan, tables, a.category)
        rename_conditions(plan, tables)
        fix_temperature_condition(plan, tables, a.category)
        conds_added += add_analysis_conditions(plan, tables)
        repair = errs[:8]
        errs = check(plan, table_ids, a.category)

    if a.category == "化学成分":
      for _t in (plan.get("tables") or []):
        _meta = next((x for x in tables if x.get("table_id") == _t.get("table_id")), None)
        if not _meta or any(b.get("default_operator") for b in (_t.get("blocks") or [])):
            continue
        _g = parse_grid(_meta.get("grid_text") or "")
        _bare = any(re.match(r"^\d+(\.\d+)?$", v) for v in _g.values())
        if _bare:
            plan.setdefault("gaps", []).append(
                {"table_id": _t.get("table_id"),
                 "reason": "单值语义未标注（上限/下限/精确），按原值保留"})
    _planned = {t.get("table_id") for t in (plan.get("tables") or [])}
    for _tid in [x for x in s4_ev if x not in _planned]:
        plan.setdefault("gaps", []).append(
            {"table_id": _tid, "reason": "S4 data table not planned"})
    if not (plan.get("tables") if isinstance(plan, dict) else None) and not s4_ev:
        plan.setdefault("gaps", []).append(
            {"category": a.category, "reason": "no S4 evidence table", "chunk_id": ""})

    out = {"doc": a.doc, "category": a.category, "elapsed_s": round(time.time() - t0, 1),
           "call_s": call_sec, "usage": usage, "repair": repair, "plan": plan,
           "format": fmt, "format_source": fmt_src, "examples_used": [e.get("id") for e in picked],
           "dropped_inspection": dropped, "stripped_heat": stripped,
           "duplicate_cols_dropped": dup_dropped,
           "item_names_normalized": names_norm, "side_by_side_fixed": side_fixed,
           "analysis_conditions_added": conds_added, "model_had_conditions": model_had_conds,
           "rule_errors": check_b1(plan, tables, a.category),
           "validation": errs, "raw": raw[:2000]}
    print(json.dumps({k: out[k] for k in ("doc", "category", "elapsed_s", "call_s",
                                          "repair", "validation", "side_by_side_fixed")},
                     ensure_ascii=False, indent=2))
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


