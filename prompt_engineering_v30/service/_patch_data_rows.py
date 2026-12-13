# -*- coding: utf-8 -*-
"""Clamp data_rows to start after header rows."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def fix_data_rows(plan, tables):
    """data_rows must not start inside header rows."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        hn = int(meta.get("header_rows") or 0)
        nrows = int(meta.get("n_rows") or 0)
        for b in t.get("blocks") or []:
            dr = b.get("data_rows") or {}
            try:
                frm = int(dr.get("from", hn))
            except Exception:
                frm = hn
            try:
                to = int(dr.get("to", nrows - 1))
            except Exception:
                to = nrows - 1
            new_from = max(frm, hn)
            new_to = min(to, max(hn, nrows - 1))
            if new_from != frm or new_to != to:
                b["data_rows"] = {"from": new_from, "to": new_to}
                n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""\n        fix_continuation_rows(plan, tables)\n""",
              """\n        fix_continuation_rows(plan, tables)\n        fix_data_rows(plan, tables)\n""")
s = s.replace("""\n    fix_continuation_rows(plan, tables)\n""",
              """\n    fix_continuation_rows(plan, tables)\n    fix_data_rows(plan, tables)\n""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
