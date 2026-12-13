# -*- coding: utf-8 -*-
"""S6: row_filter + note rows + grade split (N8/N10)."""
import io

S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s6 = io.open(S6, encoding="utf-8").read()

# 1) row_filter + note rows
OLD = '''    for r in range(r0, r1 + 1):
        base = {}'''
NEW = '''    filters = block.get("row_filter") or []
    if isinstance(filters, str):
        filters = [filters]
    filters = [str(f) for f in filters if f] + ["^按.*比例", "^(注|说明|备注|合计|小计)"]
    for r in range(r0, r1 + 1):
        _label = " ".join(cell(rows, r, c) for c in range(0, min(2, len(rows[r]))))
        if any(re.search(f, _label) for f in filters):
            continue
        base = {}'''
assert OLD in s6
s6 = s6.replace(OLD, NEW, 1)

# 2) nested helper after apply_row_op
OLD = '''        if op and val and not any(s in val for s in ("≤", "≥", "<", ">", "~", "～")):
            rec["标准要求"] = op + val'''
NEW = '''        if op and val and not any(s in val for s in ("≤", "≥", "<", ">", "~", "～")):
            rec["标准要求"] = op + val

    def split_grade(rec):
        g = str(rec.get("材料牌号") or "")
        if " " in g:
            head, tail = g.split(" ", 1)
            if any(k in tail for k in ("分析", "状态", "退火", "固溶", "淬火", "回火", "正火")):
                rec["材料牌号"] = head
                rec.setdefault("分析类型" if "分析" in tail else "试样状态", tail.strip())'''
assert OLD in s6
s6 = s6.replace(OLD, NEW, 1)

# 3) call split_grade before the three _table assignments
for indent in ("                ", "                    "):
    old = indent + 'rec["_table"] = table_id'
    new = indent + 'split_grade(rec)\n' + indent + 'rec["_table"] = table_id'
    s6 = s6.replace(old, new)

io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched", s6.count("split_grade(rec)"))
