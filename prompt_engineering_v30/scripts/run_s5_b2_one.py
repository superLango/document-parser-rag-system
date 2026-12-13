#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run S5-B2 (ClauseSupplementAgent) for one (doc, category)."""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(ROOT, "validators"))
from validate_s5_b2 import check_b2  # noqa: E402
from vocab_service import items_for, methods_for, norm_item, latest_method  # noqa: E402

ROLE_BY_HEADER = {
    "材料牌号": "grade", "牌号": "grade", "钢级": "grade",
    "检验项目": "item", "项目名称": "item", "项目": "item",
    "取样部位": "sampling_position", "取样位置": "sampling_position",
    "取样数量": "sampling_quantity",
    "取样方向": "sampling_direction",
    "取样说明": "sampling_note",
    "试验方法": "method", "检验方法的章节号": "method", "检验方法": "method",
    "试验温度": "temperature",
}


def call(base_url, model, messages, schema, timeout=600):
    body = {"model": model, "messages": messages, "temperature": 0, "top_p": 0.8,
            "presence_penalty": 0, "max_tokens": 8192,
            "chat_template_kwargs": {"enable_thinking": False},
            "structured_outputs": {"json": schema}}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode("utf-8"))
    return d["choices"][0]["message"].get("content") or "", round(time.time() - t0, 1), d.get("usage") or {}


def parse_json(raw):
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        o = json.loads(raw)
        return o if isinstance(o, dict) else None
    except Exception:
        pass
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    i = raw.find("{")
    if i >= 0:
        try:
            o, _ = json.JSONDecoder().raw_decode(raw[i:])
            return o if isinstance(o, dict) else None
        except Exception:
            return None
    return None


def grid_rows(chunk):
    return [" ".join("[R%d|C%d]%s" % (ri, ci, str((c.get("text") if isinstance(c, dict) else c) or ""))
                     for ci, c in enumerate(row)) for ri, row in enumerate(chunk["table_ir"]["rows"])]


def support_tables(chunks, heat=False, force_ids=None):
    out = []
    force = set(force_ids or [])
    for c in chunks:
        if c.get("chunk_type") != "table" or not (c.get("table_ir") or {}).get("rows"):
            continue
        rows = [str((x.get("text") if isinstance(x, dict) else x) or "").strip()
                for x in c["table_ir"]["rows"][0]]
        forced = c["chunk_id"] in force
        if heat:
            title = (c.get("title") or "") + " ".join(rows)
            if not forced and not re.search(r"热处理|固溶|时效|淬火|回火|退火|正火", title):
                continue
            out.append({"table_id": c["chunk_id"], "caption": c.get("title") or "",
                        "columns": [{"col": i, "role": "value"} for i in range(len(rows))],
                        "rows": grid_rows(c)})
            continue
        cols = [{"col": i, "role": ROLE_BY_HEADER[h]} for i, h in enumerate(rows) if h in ROLE_BY_HEADER]
        if forced or (sum(1 for x in cols if x["role"] == "item") and len(cols) >= 2):
            out.append({"table_id": c["chunk_id"], "caption": c.get("title") or "",
                        "columns": cols or [{"col": i, "role": "value"} for i in range(len(rows))],
                        "rows": grid_rows(c)})
    return out


PTR_RE = re.compile(r"(应符合|符合|按|见|参照)\s*表\s*[A-Za-z]?\s*\d+")
UNIT_RE = re.compile(r"\d+(?:\.\d+)?\s*(%|MPa|GPa|°C|℃|K|J|HBW|HRC|HV|mm|h|min)")
POINTER_FILTER = os.environ.get("B2_POINTER_FILTER", "1") != "0"


def dedupe_clauses(pred):
    if not isinstance(pred, dict):
        return pred
    seen, out, dropped = set(), [], []
    for r in pred.get("clause_records") or []:
        text = str(r.get("标准要求") or "")
        if POINTER_FILTER and PTR_RE.search(text) and not UNIT_RE.search(text):
            dropped.append(r)
            continue
        key = (r.get("chunk_id"), r.get("项目名称"), r.get("标准要求"), r.get("quote"))
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    pred["clause_records"] = out
    pred["pointer_dropped"] = dropped
    return pred


def _method_fallbacks(category):
    try:
        p = os.path.join(ROOT, "s5_b2_supplement", "config", "method_overrides.json")
        d = json.load(open(p, encoding="utf-8"))
        return d.get(category) or {}
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--category", required=True)
    ap.add_argument("--index", default=os.path.join(REPO, "V2/data/b1_183_index"))
    ap.add_argument("--b1", default="")
    ap.add_argument("--s4", default="")
    ap.add_argument("--common", default="")
    ap.add_argument("--fields", default="取样数量,取样位置,试验方法")
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-clause-records", action="store_true",
                    help="B1 already produced a table plan: suppress clause_records")
    ap.add_argument("--repair", type=int, default=0,
                    help="1=validation failure triggers one repair call")
    a = ap.parse_args()

    t0 = time.time()
    doc = json.load(open(os.path.join(a.index, a.doc, "structure_chunks.json"), encoding="utf-8"))
    chunks = doc.get("chunks") or []
    meta = doc.get("doc_meta") or {}

    ev_ids = set()
    ev_tables, supp_tables = [], []
    if a.s4 and os.path.exists(a.s4):
        s4 = json.load(open(a.s4, encoding="utf-8")).get("pred") or {}
        ev_ids = {e.get("chunk_id") for e in s4.get("evidence") or []}
        ev_tables = [e.get("chunk_id") for e in s4.get("evidence") or []
                     if str(e.get("chunk_id") or "").startswith("TBL_")]
        supp_tables = [e.get("chunk_id") for e in s4.get("evidence") or []
                       if (e.get("role") or "data") == "supplement"
                       and str(e.get("chunk_id") or "").startswith("TBL_")]
    clauses = [{"chunk_id": c["chunk_id"], "title": c.get("title") or "", "text": c.get("text") or ""}
               for c in chunks if c.get("chunk_type") == "section" and c["chunk_id"] in ev_ids]
    if not clauses:
        clauses = [{"chunk_id": c["chunk_id"], "title": c.get("title") or "", "text": c.get("text") or ""}
                   for c in chunks if c.get("chunk_type") == "section"
                   and re.search(r"应不大于|应不小于|≤|≥", c.get("text") or "")]
    method = [{"chunk_id": c["chunk_id"], "title": c.get("title") or "", "text": c.get("text") or ""}
              for c in chunks if c.get("chunk_type") == "section"
              and re.search(r"试验方法|按\s*GB|GB/T", c.get("text") or "")]

    tables = support_tables(chunks, heat=(a.category == "热处理制度"),
                            force_ids=(ev_tables if a.category == "热处理制度" else supp_tables))
    table_id = ""
    if a.b1 and os.path.exists(a.b1):
        plan = json.load(open(a.b1, encoding="utf-8")).get("plan") or {}
        ts = plan.get("tables") or []
        table_id = ts[0].get("table_id") if ts else ""
    fields = [x.strip() for x in a.fields.split(",") if x.strip()]

    common_obj = None
    if a.common and os.path.exists(a.common):
        common_obj = json.load(open(a.common, encoding="utf-8"))

    payload = {"category": a.category,
               "document_meta": {"doc_id": a.doc, "title": meta.get("title") or "",
                                 "standard_no": str(meta.get("标准编号") or "")},
               "clauses": clauses,
               "requests": [{"table_id": table_id, "fields": fields}] if table_id else [],
               "method_fallbacks": _method_fallbacks(a.category),
               "method_clauses": method,
               "support_tables": tables,
               "common": common_obj or {},
               "clause_records_allowed": not a.no_clause_records,
               "item_vocab": [{"name": x["name"], "aliases": x["aliases"], "unit": x["unit"]}
                              for x in items_for(a.category)[:60]],
               "method_vocab": [{"standard_no": m["standard_no"], "name": m["name"],
                                 "aliases": m["aliases"][:6], "year": m["year"]}
                                for m in sorted(methods_for(a.category),
                                                key=lambda z: -int(z.get("year") or 0))[:40]]}

    prompt = open(os.path.join(ROOT, "s5_b2_supplement", "prompt.md"), encoding="utf-8").read()
    preamble = open(os.path.join(ROOT, "_shared", "system_preamble.md"), encoding="utf-8").read()
    schema = json.load(open(os.path.join(ROOT, "s5_b2_supplement", "schema.json"), encoding="utf-8"))
    examples = [json.loads(l) for l in open(os.path.join(ROOT, "s5_b2_supplement", "examples.jsonl"),
                                            encoding="utf-8") if l.strip()]
    msgs = [{"role": "system", "content": preamble.strip() + "\n\n" + prompt.strip()}]
    for i, ex in enumerate(examples):
        msgs.append({"role": "user", "content": "示例 %d：\n%s" % (i + 1, json.dumps(ex["input"], ensure_ascii=False))})
        msgs.append({"role": "assistant", "content": json.dumps(ex["expected"], ensure_ascii=False)})
    msgs.append({"role": "user", "content": json.dumps(payload, ensure_ascii=False)})

    raw, call_sec, usage = call(a.base_url, a.model, msgs, schema)
    pred = parse_json(raw)
    if pred is None:
        try:
            with open(a.out + ".raw.txt", "w", encoding="utf-8") as _f:
                _f.write(raw or "")
        except Exception:
            pass
    pred = dedupe_clauses(pred) if pred else pred
    errs = check_b2(pred, chunks) if pred else [{"code": "NOT_JSON", "path": "$", "detail": ""}]
    repair = []
    if errs and getattr(a, "repair", 0):
        fix = list(msgs) + [{"role": "assistant", "content": raw},
                            {"role": "user", "content": "上次输出有误：" + json.dumps(
                                [{"code": e["code"], "path": e["path"]} for e in errs[:8]], ensure_ascii=False) +
                             "。只修正这些错误，重新输出完整 JSON。"}]
        raw2, sec2, usage2 = call(a.base_url, a.model, fix, schema)
        call_sec += sec2
        pred = parse_json(raw2)
        pred = dedupe_clauses(pred) if pred else pred
        repair = [e["code"] for e in errs[:8]]
        errs = check_b2(pred, chunks) if pred else [{"code": "NOT_JSON", "path": "$", "detail": ""}]

    if pred and a.no_clause_records:
        _sup = pred.get("clause_records") or []
        pred["clause_records"] = []
        pred["clause_records_suppressed"] = len(_sup)

    if pred:
        for s in pred.get("supplements") or []:
            f = s.get("fields") or {}
            if f.get("试验方法"):
                f["试验方法"] = latest_method(f["试验方法"], a.category)
        for c in pred.get("clause_records") or []:
            if c.get("项目名称"):
                c["项目名称"] = norm_item(c["项目名称"], a.category)
            if c.get("试验方法"):
                c["试验方法"] = latest_method(c["试验方法"], a.category)

    out = {"doc": a.doc, "category": a.category, "elapsed_s": round(time.time() - t0, 1),
           "call_s": call_sec, "usage": usage, "repair": repair, "pred": pred,
           "validation": errs, "requests": payload["requests"],
           "support_tables": [t["table_id"] for t in tables], "method_clauses": [m["chunk_id"] for m in method]}
    print(json.dumps({k: out[k] for k in ("doc", "category", "elapsed_s", "call_s", "repair",
                                          "validation", "support_tables", "method_clauses")},
                     ensure_ascii=False, indent=2))
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
