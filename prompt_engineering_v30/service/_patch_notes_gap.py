# -*- coding: utf-8 -*-
"""S4 notes: single-value upper limit; S4 table coverage gaps."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

# collect supplement notes from S4 evidence
old = '''    if a.s4 and os.path.exists(a.s4):
        # B1 only sees tables that S4 produced as data for this category
        tables = [t for t in tables if t["table_id"] in set(s4_ev)]'''
new = '''    s4_notes = ""
    if a.s4 and os.path.exists(a.s4):
        # B1 only sees tables that S4 produced as data for this category
        tables = [t for t in tables if t["table_id"] in set(s4_ev)]
        try:
            _by = {c.get("chunk_id"): c for c in chunks}
            _notes = []
            _s4raw = json.load(open(a.s4, encoding="utf-8"))
            _p = _s4raw.get("pred") or _s4raw
            for e in _p.get("evidence") or []:
                if (e.get("role") or "data") == "supplement" and str(e.get("chunk_id", "")).startswith("SEC_"):
                    ch = _by.get(e.get("chunk_id")) or {}
                    if ch.get("text"):
                        _notes.append(str(ch.get("text")))
            s4_notes = " ".join(_notes)[:4000]
        except Exception:
            s4_notes = ""'''
assert old in s
s = s.replace(old, new, 1)

# payload
s = s.replace('''               "s4_evidence": s4_ev,
               "tables": tables}''','''               "s4_evidence": s4_ev,
               "s4_notes": s4_notes,
               "tables": tables}''')

# enforce upper limit with global op from notes
old = '''def enforce_upper_limit(plan, tables):
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("upper_limit_hint")
        if not h:
            continue
        for b in t.get("blocks") or []:
            b["default_operator"] = h.get("default_operator") or "≤"
            n += 1
    return n'''
new = '''def enforce_upper_limit(plan, tables, default_op=""):
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("upper_limit_hint")
        op = (h or {}).get("default_operator") or default_op
        if not op:
            continue
        for b in t.get("blocks") or []:
            b["default_operator"] = op
            n += 1
    return n'''
assert old in s
s = s.replace(old, new, 1)

# call: infer global op from s4_notes for chemistry
s = s.replace('''    enforce_upper_limit(plan, tables)''',
              '''    _glob_op = "≤" if (a.category == "化学成分" and re.search(
        r"单个(数值|值)?[^。；]{0,16}(上限|最大)|单个值均为(上限|最大)", s4_notes)) else ""
    enforce_upper_limit(plan, tables, _glob_op)''')

# coverage gaps for unplanned S4 tables
old = '''    if not (plan.get("tables") if isinstance(plan, dict) else None) and not s4_ev:'''
new = '''    _planned = {t.get("table_id") for t in (plan.get("tables") or [])}
    for _tid in [x for x in s4_ev if x not in _planned]:
        plan.setdefault("gaps", []).append(
            {"table_id": _tid, "reason": "S4 data table not planned"})
    if not (plan.get("tables") if isinstance(plan, dict) else None) and not s4_ev:'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
