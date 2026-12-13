# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

s = s.replace('def drop_generic_items(plan):', 'def drop_generic_items(plan, category=""):')
old = '''            items = b.get("item_groups") or []
            if items and all((it.get("name") or "") in generic for it in items):
                b["item_groups"] = []
                n += 1'''
new = '''            items = b.get("item_groups") or []
            if items and all((it.get("name") or "") in generic for it in items):
                if ax.get("role") == "item":
                    b["item_groups"] = []
                else:
                    for it in items:
                        it["name"] = category or "技术条件"
                n += 1'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace("drop_generic_items(plan)", "drop_generic_items(plan, a.category)")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
