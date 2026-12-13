# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()
old = '''        for c, leaf in paths.items():
            if "°" not in leaf:
                continue'''
new = '''        for c, leaf in paths.items():
            if "°" not in leaf and "circ" not in leaf.lower():
                continue'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
