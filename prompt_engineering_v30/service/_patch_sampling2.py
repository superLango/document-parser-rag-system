# -*- coding: utf-8 -*-
"""Improve sampling table detection by header paths."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s4_one.py"
s = io.open(P, encoding="utf-8").read()

old = '''        title = str(c.get("title") or "")
        if not any(k in title for k in ("检验项目", "取样", "试验和检验")):
            continue'''
new = '''        title = str(c.get("title") or "")
        ti = c.get("table_ir") or {}
        heads = " ".join("/".join(str(x) for x in p) for p in (ti.get("header_paths") or []))
        if not any(k in title for k in ("检验项目", "取样", "试验和检验")) and \\
                not any(k in heads for k in ("取样", "检验项目", "试验方法")):
            continue'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
