# -*- coding: utf-8 -*-
"""N1/N4/N2/N6/N5/N7: axis guards + condition name/join + structural defaults."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"

s = io.open(B1, encoding="utf-8").read()

FN = '''LEVEL_WORDS = ("质量等级", "验收等级", "等级", "级别")


def fix_axis_conditions(plan):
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
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    enforce_subrows(plan, tables)
    enrich_header_temperature(plan, tables, a.category)""",
              """    enforce_subrows(plan, tables)
    fix_axis_conditions(plan)
    normalize_structure_fields(plan)
    enrich_header_temperature(plan, tables, a.category)""")
s = s.replace("""        enforce_subrows(plan, tables)
        enrich_header_temperature(plan, tables, a.category)""",
              """        enforce_subrows(plan, tables)
        fix_axis_conditions(plan)
        normalize_structure_fields(plan)
        enrich_header_temperature(plan, tables, a.category)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

# S6: join duplicate condition names instead of overwrite (matrix + items)
s6 = io.open(S6, encoding="utf-8").read()
old = '''                        if cval:
                            rec[cname] = cval'''
new = '''                        if cval:
                            if cname in rec:
                                rec[cname] = str(rec[cname]) + "；" + str(cval)
                            else:
                                rec[cname] = cval'''
assert old in s6
s6 = s6.replace(old, new, 1)
old = '''                    if cval:
                        if cname in rec and cname.endswith("制度"):
                            rec[cname] = str(rec[cname]) + "；" + str(cval)
                        else:
                            rec[cname] = cval'''
new = '''                    if cval:
                        if cname in rec:
                            rec[cname] = str(rec[cname]) + "；" + str(cval)
                        else:
                            rec[cname] = cval'''
assert old in s6
s6 = s6.replace(old, new, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
