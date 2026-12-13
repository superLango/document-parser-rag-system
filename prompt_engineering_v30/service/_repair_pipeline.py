# -*- coding: utf-8 -*-
"""One-off repair for run_full_pipeline_concurrent.py mojibake."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_full_pipeline_concurrent.py"
b = open(P, "rb").read()
if b.startswith(b"\xef\xbb\xbf"):
    b = b[3:]
s = b.decode("utf-8", errors="replace")
t = s.encode("gb18030").decode("utf-8", errors="replace")
lines = t.splitlines()
lines[53] = '        if cat == "热处理制度":'
lines[111] = '            if cat != "热处理制度":'
io.open(P, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
print("repaired", len(lines))
