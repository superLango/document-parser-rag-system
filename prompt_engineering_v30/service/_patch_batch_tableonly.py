# -*- coding: utf-8 -*-
"""Batching: table-count only (drop column dimension)."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

old = '''    batch_chars = int(os.environ.get("B1_BATCH_CHARS", "50000"))
    batch_tables = int(os.environ.get("B1_BATCH_TABLES", "8"))
    batch_cols = int(os.environ.get("B1_BATCH_COLS", "40"))

    def _split_groups(tabs):
        groups, cur, acc, ccols = [], [], 0, 0
        for t in tabs:
            n = len(t.get("grid_text") or "")
            w = int(t.get("n_cols") or 0)
            if cur and (acc + n > batch_chars or len(cur) >= batch_tables
                        or ccols + w > batch_cols):
                groups.append(cur)
                cur, acc, ccols = [], 0, 0
            cur.append(t)
            acc += n
            ccols += w
        if cur:
            groups.append(cur)
        return groups'''
new = '''    batch_chars = int(os.environ.get("B1_BATCH_CHARS", "50000"))
    batch_tables = int(os.environ.get("B1_BATCH_TABLES", "4"))

    def _split_groups(tabs):
        groups, cur, acc = [], [], 0
        for t in tabs:
            n = len(t.get("grid_text") or "")
            if cur and (acc + n > batch_chars or len(cur) >= batch_tables):
                groups.append(cur)
                cur, acc = [], 0
            cur.append(t)
            acc += n
        if cur:
            groups.append(cur)
        return groups'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
