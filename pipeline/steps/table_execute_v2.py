import argparse
import json
import pathlib
import re

FIELDS = ["材料牌号", "项目名称", "标准要求", "单位", "试验方法", "尺寸厚度",
          "试样状态", "取样位置", "取样方向", "试验温度", "取样数量", "取样说明"]


def clean(x):
    return re.sub(r"\s+", " ", str(x or "")).strip()


def grid(chunk):
    ir = chunk.get("table_ir") or {}
    return [[clean(c.get("text") if isinstance(c, dict) else c) for c in row] for row in ir.get("rows") or []]


def leaf(path):
    vals = [clean(x) for x in path if clean(x)]
    return vals[-1] if vals else ""


def unit_of(path):
    text = " ".join(clean(x) for x in path)
    m = re.search(r"(MPa|GPa|HBW|HBS|HRC|HV|J|kJ|%|mm|μm|um|℃|°C|g|kg)", text)
    return m.group(1) if m else ""


def cond_of(path):
    for x in path:
        x = clean(x)
        if re.search(r"(≤|≥|<|>|~|～)", x):
            return x
    return ""


def strip_declared_markers(value, markers):
    text = clean(value)
    for m in markers or []:
        if m:
            text = text.replace(str(m), "")
    return text.strip()


def make_row():
    return {f: "" for f in FIELDS}


def record_item_name(path):
    vals = [clean(x) for x in path if clean(x)]
    if not vals:
        return ""
    # Group-level labels such as "化学成分(质量分数)/%" are not the item.
    name = vals[0]
    if len(vals) > 1:
        name = vals[1] if vals[1] not in ("不小于", "不大于", "≥", "≤") else vals[0]
    # Remove unit/operator suffix from the item name, but keep thickness/temperature condition.
    name = re.sub(r"/\s*(MPa|GPa|%|mm|μm|um|℃|°C|J|HBW|HRC|HV)\s*$", "", name, flags=re.I)
    name = re.sub(r"(不小于|不大于|≥|≤)\s*$", "", name)
    conds = [v for v in vals[1:] if re.search(r"(≤|≥|<|>|~|～)", v)]
    for c in conds:
        if c not in name:
            name += c
    return name.strip()


def operator_of(path):
    text = " ".join(clean(x) for x in path)
    text = re.sub(r"(?:≤|≥|\\leqslant|\\geqslant|<=|>=|>|<)\s*\d+(?:\s*[~-]\s*\d+)?", " ", text)
    if "不小于" in text or "≥" in text:
        return "≥"
    if "不大于" in text or "≤" in text:
        return "≤"
    return ""


def extras_for(roles, row):
    out = {}
    if not roles:
        return out
    for r in roles:
        col = r["col"]
        if col >= len(row):
            continue
        role = r.get("role")
        name = r.get("name") or leaf(r.get("header_path") or [])
        if role in ("grade", "status", "dimension", "temperature", "direction"):
            continue
        if role.startswith("sampling_") or role in ("method", "unit", "item"):
            continue
        if name and clean(row[col]):
            out[name] = clean(row[col])
    return out


def identify(roles):
    by = {}
    for r in roles:
        by.setdefault(r.get("role"), []).append(r)
    return by


def apply_attr_conditions(rec, item, plan):
    for key, value in (item.get("condition") or {}).items():
        value = clean(value)
        if not value:
            continue
        if key == "试验温度" and not rec.get("试验温度"):
            rec["试验温度"] = value
        elif key == "取样方向" and not rec.get("取样方向"):
            rec["取样方向"] = value
    hp = [clean(x) for x in (item.get("header_path") or []) if clean(x)]
    text = " ".join(hp)
    m = re.search(r"(-?\d+\s*[°℃]\s*C?|室温|高温|低温)", text)
    if m and not rec.get("试验温度"):
        rec["试验温度"] = m.group(1)
    d = re.search(r"(纵向|横向|轴向|径向|弦向)", text)
    if d and not rec.get("取样方向"):
        rec["取样方向"] = d.group(1)
    for ca in plan.get("column_attrs") or []:
        if ca.get("col") != item.get("col"):
            continue
        v = clean(ca.get("attr_value") or "")
        if not v:
            continue
        if re.search(r"\d\s*[°℃]|室温|高温|低温", v) and not rec.get("试验温度"):
            rec["试验温度"] = v
        elif re.search(r"纵向|横向|轴向|径向|弦向", v) and not rec.get("取样方向"):
            rec["取样方向"] = v


def apply_plan_conditions(rec, plan, row):
    row_level = bool((plan.get("row_filter") or {}).get("conditions")) or \
        str((plan.get("row_axis") or {}).get("role") or "") == "condition"
    for cc in plan.get("conditions") or []:
        ci = cc.get("col")
        if not isinstance(ci, int) or ci >= len(row):
            continue
        val = clean(row[ci])
        if not val:
            continue
        label = str(cc.get("label") or "")
        if re.search(r"温度|temperature", label, re.I) and (row_level or not rec.get("试验温度")):
            rec["试验温度"] = val
        elif re.search(r"厚度|直径|尺寸|规格|截面|长度|宽度|外径|内径|壁厚|size|thickness|diameter", label, re.I) and (row_level or not rec.get("尺寸厚度")):
            rec["尺寸厚度"] = val
        elif not rec.get("试验条件"):
            rec["试验条件"] = "%s=%s" % (label or "条件", val)
    ra = plan.get("row_axis") or {}
    ci = ra.get("col")
    if ra.get("role") == "condition" and isinstance(ci, int) and ci < len(row):
        val = clean(row[ci])
        label = str(ra.get("name") or "")
        if val:
            if re.search(r"温度|temperature", label, re.I) and (row_level or not rec.get("试验温度")):
                rec["试验温度"] = val
            elif re.search(r"厚度|直径|尺寸|规格|截面|长度|宽度|外径|内径|壁厚|size|thickness|diameter", label, re.I) and (row_level or not rec.get("尺寸厚度")):
                rec["尺寸厚度"] = val
            elif not rec.get("试验条件"):
                rec["试验条件"] = "%s=%s" % (label or "条件", val)


def execute(plan, chunk):
    if plan.get("contract_errors"):
        return []
    g = grid(chunk)
    if not g:
        return []
    orientation = plan.get("orientation") or "wide"
    roles = plan.get("column_roles") or []
    by = identify(roles)
    start = int((plan.get("data_rows") or {}).get("from", 1))
    end = int((plan.get("data_rows") or {}).get("to", len(g) - 1))
    start = max(0, min(start, len(g) - 1))
    end = max(start, min(end, len(g) - 1))
    item_cols = [r for r in by.get("item", []) if r.get("col") is not None]
    method_cols = by.get("method", [])
    qty_cols = by.get("sampling_quantity", [])
    pos_cols = by.get("sampling_position", [])
    dir_cols = by.get("sampling_direction", [])
    note_cols = by.get("sampling_note", [])

    row_filter = plan.get("row_filter") or {}
    rf_conditions = row_filter.get("conditions") or []

    def row_matches(row):
        for cnd in rf_conditions:
            try:
                c = int(cnd.get("col"))
            except Exception:
                continue
            val = clean(row[c]) if 0 <= c < len(row) else ""
            want = clean(cnd.get("value"))
            op = cnd.get("op") or "eq"
            if op == "eq" and val != want:
                return False
            if op == "ne" and val == want:
                return False
            if op == "in":
                vals = [clean(x) for x in (cnd.get("values") or [])]
                if val not in vals:
                    return False
            if op == "contains" and want not in val:
                return False
        return True

    row_axis = plan.get("row_axis") or {}
    row_col = row_axis.get("col")
    condition_cols = plan.get("conditions") or []
    out = []
    if orientation in ("condition", "condition_rows"):
        for ri in range(start, end + 1):
            row = g[ri]
            if not row_matches(row):
                continue
            row_key = clean(row[row_col]) if isinstance(row_col, int) and row_col < len(row) else ""
            for item in item_cols:
                col = item.get("col")
                if col is None or col >= len(row):
                    continue
                req = clean(row[col])
                if not req or req in ("—", "-", "--", "/"):
                    continue
                rec = make_row()
                rec["项目名称"] = item.get("item_name") or record_item_name(item.get("header_path") or [])
                op = str(item.get("value_operator") or "").strip()
                rec["标准要求"] = req if (req[:1] in ("≤", "≥", "<", ">", "~") or re.search(r"[~～]", req) or not op or not re.match(r"^\d", req)) else (op + req).strip()
                rec["单位"] = item.get("unit") or unit_of(item.get("header_path") or [])
                label = str(row_axis.get("name") or "")
                if row_key:
                    if re.search(r"温度|temperature", label, re.I):
                        rec["试验温度"] = row_key
                    elif re.search(r"厚度|直径|尺寸|规格|截面|长度|宽度|外径|内径|壁厚|size|thickness|diameter", label, re.I):
                        rec["尺寸厚度"] = row_key
                    else:
                        rec["试验条件"] = "%s=%s" % (label or "条件", row_key)
                for cc in condition_cols:
                    ci = cc.get("col")
                    if isinstance(ci, int) and ci < len(row) and clean(row[ci]):
                        lab = str(cc.get("label") or "")
                        if re.search(r"温度|temperature", lab, re.I) and not rec.get("试验温度"):
                            rec["试验温度"] = clean(row[ci])
                        elif re.search(r"厚度|尺寸|直径|size|thickness", lab, re.I) and not rec.get("尺寸厚度"):
                            rec["尺寸厚度"] = clean(row[ci])
                rec.update({k: v for k, v in extras_for(roles, row).items() if k not in rec})
                out.append(rec)
        return out

    if orientation == "matrix":
        for ri in range(start, end + 1):
            row = g[ri]
            if not row_matches(row):
                continue
            row_key = clean(row[row_col]) if isinstance(row_col, int) and row_col < len(row) else ""
            if str(plan.get("category") or "") in ("无损检测", "探伤") and re.search(r"粗糙度|检查方|检测区域", row_key):
                continue
            for r in roles:
                ci = r.get("col")
                if not isinstance(ci, int) or ci == row_col or ci >= len(row):
                    continue
                val = clean(row[ci])
                if not val or val in ("—", "-", "--", "/"):
                    continue
                rec = make_row()
                rec["项目名称"] = r.get("item_name") or leaf(r.get("header_path") or []) or str(r.get("name") or "")
                rec["标准要求"] = val
                rec["单位"] = r.get("unit") or unit_of(r.get("header_path") or [])
                if row_key:
                    if r.get("role") in ("grade", "status"):
                        rec["材料牌号"] = row_key
                    else:
                        rec["试验条件"] = "%s=%s" % (str(row_axis.get("name") or "条件"), row_key)
                rec.update({k: v for k, v in extras_for(roles, row).items() if k not in rec})
                out.append(rec)
        return out

    if orientation == "transposed":
        item_col = int(plan.get("item_col", 0))
        grade_cols = [r for r in roles if r.get("role") == "grade" and r.get("col") != item_col]
        if not grade_cols:
            grade_cols = [r for r in roles if r.get("col") != item_col][1:]
        for ri in range(start, end + 1):
            row = g[ri]
            if not row_matches(row):
                continue
            item = clean(row[item_col]) if item_col < len(row) else ""
            if not item:
                continue
            for gr in grade_cols:
                col = gr["col"]
                if col >= len(row):
                    continue
                req = clean(row[col])
                if not req or req in ("—", "-", "/"):
                    continue
                rec = make_row()
                rec["项目名称"] = item
                rec["标准要求"] = (operator_of([item]) + req).strip()
                rec["材料牌号"] = leaf(gr.get("header_path") or []) or gr.get("name") or ""
                rec["单位"] = unit_of(gr.get("header_path") or []) or plan.get("default_unit", "")
                rec.update({k: v for k, v in extras_for(roles, row).items() if k not in rec})
                out.append(rec)
        return out

    if orientation == "long":
        item_col = item_cols[0]["col"] if item_cols else 0
        for ri in range(start, end + 1):
            row = g[ri]
            item = clean(row[item_col]) if item_col < len(row) else ""
            if not item:
                continue
            rec = make_row()
            rec["项目名称"] = item
            # common long-table columns: requirement, method, sampling
            for role, key in (("requirement", "标准要求"), ("method", "试验方法"),
                              ("sampling_quantity", "取样数量"),
                              ("sampling_position", "取样位置"),
                              ("sampling_direction", "取样方向"),
                              ("sampling_note", "取样说明")):
                cols = by.get(role) or []
                for c in cols:
                    if c["col"] < len(row) and clean(row[c["col"]]):
                        rec[key] = clean(row[c["col"]])
                        break
            rec.update({k: v for k, v in extras_for(roles, row).items() if k not in rec})
            out.append(rec)
        return out

    # wide
    for ri in range(start, end + 1):
        row = g[ri]
        if not row_matches(row):
            continue
        context = {}
        for r in roles:
            if r.get("role") in ("grade", "status", "dimension", "temperature", "direction"):
                if r["col"] < len(row) and clean(row[r["col"]]):
                    context[r["role"]] = clean(row[r["col"]])
        for item in item_cols:
            col = item.get("col")
            if col is None or col >= len(row):
                continue
            req = clean(row[col])
            req = (req.replace("\\leqslant", "≤").replace("\\geqslant", "≥")
                      .replace("\\leq", "≤").replace("\\geq", "≥"))
            if not req or req in ("—", "-", "--", "/"):
                continue
            rec = make_row()
            rec["项目名称"] = item.get("item_name") or record_item_name(item.get("header_path") or [])
            op = str(item.get("value_operator") or "").strip()
            if req[:1] in ("≤", "≥", "<", ">", "~") or re.search(r"[~～]", req) or not op or not re.match(r"^\d", req):
                rec["标准要求"] = req
            else:
                rec["标准要求"] = (op + req).strip()
            rec["单位"] = item.get("unit") or unit_of(item.get("header_path") or [])
            apply_attr_conditions(rec, item, plan)
            apply_plan_conditions(rec, plan, row)
            markers = plan.get("footnote_markers") or []
            strip_roles = set(plan.get("strip_footnote_from") or [])
            grade = context.get("grade", "")
            dim = context.get("dimension", "") or cond_of(item.get("header_path") or [])
            if "grade" in strip_roles:
                grade = strip_declared_markers(grade, markers)
            if "dimension" in strip_roles:
                dim = strip_declared_markers(dim, markers)
            rec["材料牌号"] = grade
            rec["试样状态"] = context.get("status", "")
            rec["尺寸厚度"] = dim
            if context.get("temperature") and not rec.get("试验温度"):
                rec["试验温度"] = context.get("temperature")
            if context.get("direction") and not rec.get("取样方向"):
                rec["取样方向"] = context.get("direction")
            if item.get("direction") and not rec.get("取样方向"):
                rec["取样方向"] = item.get("direction")
            for c in method_cols:
                if c["col"] < len(row) and clean(row[c["col"]]):
                    rec["试验方法"] = clean(row[c["col"]])
                    break
            for c in qty_cols:
                if c["col"] < len(row) and clean(row[c["col"]]):
                    rec["取样数量"] = clean(row[c["col"]])
                    break
            for c in pos_cols:
                if c["col"] < len(row) and clean(row[c["col"]]):
                    rec["取样位置"] = clean(row[c["col"]])
                    break
            for c in dir_cols:
                if c["col"] < len(row) and clean(row[c["col"]]):
                    rec["取样方向"] = clean(row[c["col"]])
                    break
            for c in note_cols:
                if c["col"] < len(row) and clean(row[c["col"]]):
                    rec["取样说明"] = clean(row[c["col"]])
                    break
            extras = extras_for(roles, row)
            rec.update({k: v for k, v in extras.items() if k not in rec})
            out.append(rec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plans-dir", required=True)
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    chunks = {c["chunk_id"]: c for c in json.loads(pathlib.Path(a.chunks).read_text(encoding="utf-8"))["chunks"]}
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for p in pathlib.Path(a.plans_dir).glob("*/plan.json"):
        data = json.loads(p.read_text(encoding="utf-8"))
        category = data.get("category") or p.parent.name
        records = []
        seen = set()
        for plan in data.get("plans") or []:
            chunk = chunks.get(str(plan.get("chunk_id") or ""))
            if not chunk:
                continue
            for r in execute(plan, chunk):
                rec = {f: r.get(f, "") for f in FIELDS}
                extras = {k: v for k, v in r.items() if k not in FIELDS and v}
                if extras:
                    rec["_extra"] = extras
                key = json.dumps(rec, ensure_ascii=False, sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    records.append(rec)
        d = out / p.parent.name
        d.mkdir(parents=True, exist_ok=True)
        (d / "records.json").write_text(json.dumps({"category": category, "records": records}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(category, len(records), flush=True)


if __name__ == "__main__":
    main()
