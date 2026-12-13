# -*- coding: utf-8 -*-
"""B1 input batching: split tables by grid chars, merge plans (no truncation)."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

OLD = '''    raw, call_sec, usage = call(a.base_url, a.model, msgs, schema)
    plan = parse_json(raw)
    if not isinstance(plan, dict):
        plan = {}
    plan, dropped, stripped = sanitize(plan, a.category)'''

NEW = '''    batch_chars = int(os.environ.get("B1_BATCH_CHARS", "50000"))
    batch_tables = int(os.environ.get("B1_BATCH_TABLES", "8"))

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
        return groups

    groups = _split_groups(tables)
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    call_sec = 0.0
    if len(groups) <= 1:
        raw, call_sec, usage = call(a.base_url, a.model, msgs, schema)
        plan = parse_json(raw)
        if not isinstance(plan, dict):
            plan = {}
        plan, dropped, stripped = sanitize(plan, a.category)
    else:
        fmt_src = "batched-%d" % len(groups)
        ex_keep = msgs[1:-1][:4]
        merged = {"contract_version": "b1_extended_tableplan_v1",
                  "category": a.category, "header_map": [], "checks": {},
                  "tables": [], "gaps": []}
        dropped, stripped = [], []
        raw = ""
        for g in groups:
            p2 = dict(payload)
            p2["tables"] = g
            gids = {t["table_id"] for t in g}
            p2["s4_evidence"] = [x for x in payload.get("s4_evidence") or [] if x in gids]
            m2 = [msgs[0]] + ex_keep + [{"role": "user",
                                         "content": json.dumps(p2, ensure_ascii=False)}]
            r_i, s_i, u_i = call(a.base_url, a.model, m2, schema)
            call_sec += s_i
            for k in usage:
                usage[k] += int((u_i or {}).get(k) or 0)
            pi = parse_json(r_i) or {}
            pi, d_i, s_i2 = sanitize(pi, a.category)
            dropped += d_i
            stripped += s_i2
            merged["tables"] += pi.get("tables") or []
            merged["header_map"] += pi.get("header_map") or []
            merged["gaps"] += pi.get("gaps") or []
            for k, v in (pi.get("checks") or {}).items():
                merged["checks"][k] = bool(merged["checks"].get(k, True) and v)
        plan = merged'''

assert OLD in s
s = s.replace(OLD, NEW, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
