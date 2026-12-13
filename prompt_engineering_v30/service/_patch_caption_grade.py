# -*- coding: utf-8 -*-
"""Caption grade fallback for tables without a grade column."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

HELP = '''def caption_grade(caption):
    """Extract grade token from caption like '表 5-1 304/304H 锻件的力学性能'."""
    text = re.sub(r"^\\s*表\\s*[\\w.．\\-—]+\\s*", "", str(caption or ""))
    m = re.search(r"(?<![\\d.])(\\d{2,4}[A-Za-z]{0,3}(?:/\\d{2,4}[A-Za-z]{0,3})*)(?![\\d.])", text)
    return m.group(1) if m else ""


def matrix_column_attrs(plan, tables):'''
assert "def matrix_column_attrs(plan, tables):" in s
s = s.replace("def matrix_column_attrs(plan, tables):", HELP, 1)

s = s.replace('''                    "upper_limit_hint": upper_limit_hint(grid, hn, nrows),''',
              '''                    "upper_limit_hint": upper_limit_hint(grid, hn, nrows),
                    "caption_grade": caption_grade(c.get("title") or ""),''')

FN = '''def apply_caption_grade(plan, tables):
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


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""\n        inherit_continuation_attrs(plan, tables)\n""",
              """\n        inherit_continuation_attrs(plan, tables)\n        apply_caption_grade(plan, tables)\n""")
s = s.replace("""\n    inherit_continuation_attrs(plan, tables)\n""",
              """\n    inherit_continuation_attrs(plan, tables)\n    apply_caption_grade(plan, tables)\n""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)

S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s6 = io.open(S6, encoding="utf-8").read()
old = '''        _gv = str(base.get("材料牌号") or "")'''
new = '''        if not base.get("材料牌号") and block.get("default_grade"):
            base["材料牌号"] = block.get("default_grade")
        _gv = str(base.get("材料牌号") or "")'''
assert old in s6
s6 = s6.replace(old, new, 1)
old2 = '''                    rec = {"项目名称": name, "标准要求": val}
                    meta = cols_meta.get(col) or {}'''
new2 = '''                    rec = {"项目名称": name, "标准要求": val}
                    if block.get("default_grade"):
                        rec.setdefault("材料牌号", block.get("default_grade"))
                    meta = cols_meta.get(col) or {}'''
assert old2 in s6
s6 = s6.replace(old2, new2, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
