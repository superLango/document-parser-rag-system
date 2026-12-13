# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()
old = '''    for _t in (plan.get("tables") or []):
        _meta = next((x for x in tables if x.get("table_id") == _t.get("table_id")), None)'''
new = '''    if a.category == "化学成分":
      for _t in (plan.get("tables") or []):
        _meta = next((x for x in tables if x.get("table_id") == _t.get("table_id")), None)'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
