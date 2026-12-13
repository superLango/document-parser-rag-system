# -*- coding: utf-8 -*-
"""S4: always attach sampling/inspection tables as supplement (generic)."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s4_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def attach_sampling_tables(pred, chunks):
    """Docs' 检验项目/取样 tables -> supplement for every category."""
    if not isinstance(pred, dict):
        return []
    ev = pred.get("evidence") or []
    ids = {e.get("chunk_id") for e in ev}
    added = []
    for c in chunks:
        if c.get("chunk_type") != "table":
            continue
        title = str(c.get("title") or "")
        if not any(k in title for k in ("检验项目", "取样", "试验和检验")):
            continue
        if c.get("chunk_id") in ids:
            continue
        ev.append({"chunk_id": c["chunk_id"], "kind": "table", "role": "supplement",
                   "items": [], "used_for_fields": ["取样数量", "取样位置", "取样说明", "试验方法"],
                   "quote": title[:120]})
        ids.add(c["chunk_id"])
        added.append(c["chunk_id"])
        if len(added) >= 2:
            break
    pred["evidence"] = ev
    return added


def attach_continuations(pred, chunks):'''
assert "def attach_continuations(pred, chunks):" in s
s = s.replace("def attach_continuations(pred, chunks):", FN, 1)
s = s.replace("""    mgmt_dropped = exclude_management(pred, chunks)""",
              """    mgmt_dropped = exclude_management(pred, chunks)
    sampling_added = attach_sampling_tables(pred, chunks)""")
s = s.replace('''"management_dropped": mgmt_dropped,''',
              '''"management_dropped": mgmt_dropped, "sampling_added": sampling_added,''')
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
