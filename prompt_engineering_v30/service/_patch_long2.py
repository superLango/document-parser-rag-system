# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

old1 = '''            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for c in h.get("condition_cols") or []:
                if int(c) not in have:
                    name = "试验温度" if "温度" in str((h.get("column_levels") or {})) else ""
                    conds.append({"col": int(c), "name": name or "条件"})
            b["condition_columns"] = conds'''
new1 = '''            want = {int(c) for c in (h.get("condition_cols") or [])}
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
            b["condition_columns"] = conds'''
assert old1 in s
s = s.replace(old1, new1, 1)

old2 = '''            b["column_attrs"] = attrs
            n += 1'''
new2 = '''            b["column_attrs"] = [a for a in attrs
                                 if not (a.get("attr_kind") == "level" and any(
                                     x.get("attr_kind") == "direction" and
                                     int(x.get("col", -1)) == int(a.get("col", -1))
                                     for x in attrs))]
            n += 1'''
assert old2 in s
s = s.replace(old2, new2, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
