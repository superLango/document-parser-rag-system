# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s4_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''MGMT_KEYS = ("复验项目", "入厂复验", "检验项目及技术要求", "检验计划", "质量证明",
             "复检内容", "activity", "examination", "certificate", "inspection", "reference")


def exclude_management(pred, chunks):
    """Drop management/inspection-plan tables from data evidence (deterministic)."""
    dropped = []
    if not isinstance(pred, dict):
        return dropped
    by = {c.get("chunk_id"): c for c in chunks}
    ev = []
    for e in pred.get("evidence") or []:
        ch = by.get(e.get("chunk_id")) or {}
        if ch.get("chunk_type") == "table":
            ti = ch.get("table_ir") or {}
            txt = str(ch.get("title") or "")
            for p in (ti.get("header_paths") or []):
                txt += " " + "/".join(str(x) for x in p)
            low = txt.lower()
            if any(k in txt or k in low for k in MGMT_KEYS):
                dropped.append(e.get("chunk_id"))
                continue
        ev.append(e)
    pred["evidence"] = ev
    return dropped


def attach_continuations(pred, chunks):'''

assert "def attach_continuations(pred, chunks):" in s
s = s.replace("def attach_continuations(pred, chunks):", FN, 1)
s = s.replace("""    cont_added = attach_continuations(pred, chunks)""",
              """    cont_added = attach_continuations(pred, chunks)
    mgmt_dropped = exclude_management(pred, chunks)""")
s = s.replace("""        cont_added += attach_continuations(pred, chunks)""",
              """        cont_added += attach_continuations(pred, chunks)
        mgmt_dropped += exclude_management(pred, chunks)""")
s = s.replace('''"continuations_added": cont_added,''',
              '''"continuations_added": cont_added, "management_dropped": mgmt_dropped,''')
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
