#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run S4 (category evidence) for one (doc, category) on a vLLM endpoint.

Payload: doc_meta + category entry (items/cues/units) + optional S3 hint + full chunks.
Output: evidence / field_evidence / cross_standard / gaps / checks.
"""
import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(ROOT, "validators"))
import validate  # noqa: E402


def load_category(cat):
    items = json.load(open(os.path.join(ROOT, "s3_categories", "category_items.json"), encoding="utf-8"))
    cues = json.load(open(os.path.join(ROOT, "s3_categories", "category_cues.json"), encoding="utf-8"))
    it = items.get(cat) or {}
    cc = cues.get(cat) or {}
    return {"name": cat,
            "aliases": it.get("aliases") or cc.get("aliases") or [],
            "items": it.get("items") or [],
            "units": it.get("units") or [],
            "cues": cc.get("cues") or it.get("cues") or [],
            "excludes": cc.get("excludes") or it.get("excludes") or []}


def call(base_url, model, messages, schema, timeout=900):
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
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def clean_pred(pred):
    """Strip HTML/LaTeX markup from quotes so they match visible text."""
    if not isinstance(pred, dict):
        return pred
    def clean(q):
        q = re.sub(r"<[^>]+>", " ", str(q or ""))
        q = q.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        return re.sub(r"\s+", " ", q).strip()[:120]
    for e in pred.get("evidence") or []:
        e["quote"] = clean(e.get("quote"))
    for field, refs in (pred.get("field_evidence") or {}).items():
        for r in refs:
            r["quote"] = clean(r.get("quote"))
    for c in pred.get("cross_standard") or []:
        c["quote"] = clean(c.get("quote"))
    return pred


MGMT_KEYS = ("复验项目", "入厂复验", "检验项目及技术要求", "检验计划", "质量证明",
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


def attach_sampling_tables(pred, chunks):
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
        ti = c.get("table_ir") or {}
        heads = " ".join("/".join(str(x) for x in p) for p in (ti.get("header_paths") or []))
        if not any(k in title for k in ("检验项目", "取样", "试验和检验")) and \
                not any(k in heads for k in ("取样", "检验项目", "试验方法")):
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


def attach_continuations(pred, chunks):
    """Attach continuation tables (表N 续) for every selected table 表N."""
    added = []
    if not isinstance(pred, dict):
        return added
    ev = pred.get("evidence") or []
    ev_ids = {e.get("chunk_id") for e in ev}
    by_id = {c.get("chunk_id"): c for c in chunks}
    num_re = re.compile(r"表\s*([0-9]+(?:[-—][0-9]+)?)")
    for e in list(ev):
        cid = e.get("chunk_id")
        ch = by_id.get(cid) or {}
        m = num_re.search(str(ch.get("title") or ""))
        if not m:
            continue
        num = m.group(1)
        if "续" in str(ch.get("title") or ""):
            continue
        for c in chunks:
            if c.get("chunk_id") == cid or c.get("chunk_id") in ev_ids:
                continue
            if c.get("chunk_type") != "table":
                continue
            t = str(c.get("title") or "")
            if "续" not in t:
                continue
            m2 = num_re.search(t)
            if not m2 or m2.group(1) != num:
                continue
            ev.append({"chunk_id": c["chunk_id"], "kind": "table", "role": "data",
                       "items": [], "used_for_fields": ["项目名称"],
                       "quote": t[:120]})
            ev_ids.add(c["chunk_id"])
            added.append(c["chunk_id"])
    pred["evidence"] = ev
    return added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--category", required=True)
    ap.add_argument("--index", default=os.path.join(REPO, "V2/data/b1_183_index"))
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--s3", default="", help="optional S3 output json for hints")
    ap.add_argument("--out", default="")
    ap.add_argument("--repair", type=int, default=0,
                    help="1=validation failure triggers one repair call")
    a = ap.parse_args()

    t0 = time.time()
    doc = json.load(open(os.path.join(a.index, a.doc, "structure_chunks.json"), encoding="utf-8"))
    chunks = doc.get("chunks") or []
    meta = doc.get("doc_meta") or {}
    payload_chunks = [{"chunk_id": c.get("chunk_id"), "type": c.get("chunk_type"),
                       "title": c.get("title") or "", "section_path": c.get("section_path") or "",
                       "text": c.get("text") or "",
                       **({"html": c.get("html")} if c.get("html") else {})} for c in chunks]

    s3_hint = {}
    if a.s3 and os.path.exists(a.s3):
        s3 = json.load(open(a.s3, encoding="utf-8"))
        for c in (s3.get("pred") or {}).get("categories") or []:
            if c.get("name") == a.category:
                s3_hint = {"evidence": c.get("evidence") or [],
                           "cross_standard": c.get("cross_standard") or []}
                break

    payload = {"doc_meta": {"doc_id": a.doc,
                            "title": meta.get("title") or doc.get("title") or "",
                            "standard_no": str(meta.get("标准编号") or doc.get("standard_no") or ""),
                            "scope": str(meta.get("范围") or doc.get("scope") or "")},
               "category": load_category(a.category),
               "s3": s3_hint,
               "chunks": payload_chunks}

    prompt = open(os.path.join(ROOT, "s4_evidence", "prompt.md"), encoding="utf-8").read()
    preamble = open(os.path.join(ROOT, "_shared", "system_preamble.md"), encoding="utf-8").read()
    schema = json.load(open(os.path.join(ROOT, "s4_evidence", "schema.json"), encoding="utf-8"))
    examples = [json.loads(l) for l in open(os.path.join(ROOT, "s4_evidence", "examples.jsonl"),
                                            encoding="utf-8") if l.strip()]

    msgs = [{"role": "system", "content": preamble.strip() + "\n\n" + prompt.strip()}]
    for i, ex in enumerate(examples):
        msgs.append({"role": "user", "content": "示例 %d：\n%s" % (i + 1, json.dumps(
            {"doc_meta": ex["doc_meta"], "category": ex["category"], "chunks": ex["chunks"]},
            ensure_ascii=False))})
        msgs.append({"role": "assistant", "content": json.dumps(ex["expected"], ensure_ascii=False)})
    msgs.append({"role": "user", "content": json.dumps(payload, ensure_ascii=False)})

    raw, call_sec, usage = call(a.base_url, a.model, msgs, schema)
    pred = clean_pred(parse_json(raw))
    cont_added = attach_continuations(pred, chunks)
    mgmt_dropped = exclude_management(pred, chunks)
    sampling_added = attach_sampling_tables(pred, chunks)
    index = {c.get("chunk_id"): c for c in chunks}
    errs = []
    if pred is not None:
        validate.check_s4(pred, index, errs)
    repair = []
    if errs and getattr(a, "repair", 0):
        fix = list(msgs) + [{"role": "assistant", "content": raw},
                            {"role": "user", "content": "上次输出有误：" + json.dumps(
                                [{"code": e["code"], "path": e["path"]} for e in errs[:8]],
                                ensure_ascii=False) +
                             "。只修正这些错误，重新输出完整 JSON；不得新增输入中不存在的块。"}]
        raw2, sec2, usage2 = call(a.base_url, a.model, fix, schema)
        call_sec += sec2
        pred = clean_pred(parse_json(raw2))
        cont_added += attach_continuations(pred, chunks)
        mgmt_dropped += exclude_management(pred, chunks)
        repair = [e["code"] for e in errs[:8]]
        errs = []
        if pred is not None:
            validate.check_s4(pred, index, errs)

    out = {"doc": a.doc, "category": a.category, "elapsed_s": round(time.time() - t0, 1),
           "call_s": call_sec, "usage": usage, "repair": repair,
           "continuations_added": cont_added, "management_dropped": mgmt_dropped, "sampling_added": sampling_added,
           "pred": pred, "validation": errs, "raw": raw[:2000]}
    if a.out and isinstance(pred, dict) and pred.get("common"):
        cpath = os.path.join(os.path.dirname(a.out), "common.json")
        common_obj = {"schema_version": "s4.common.v1", "doc_id": a.doc,
                      "grades": pred["common"].get("grades") or {"mode": "single", "items": []},
                      "common_evidence": pred["common"].get("common_evidence") or []}
        open(cpath, "w", encoding="utf-8").write(json.dumps(common_obj, ensure_ascii=False, indent=2))
        out["common_path"] = cpath
    print(json.dumps({k: out[k] for k in ("doc", "category", "elapsed_s", "call_s", "repair", "validation")},
                     ensure_ascii=False, indent=2))
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
