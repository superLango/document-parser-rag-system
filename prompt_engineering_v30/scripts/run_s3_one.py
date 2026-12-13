#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run S3 on one document and score category recall / unknown hit."""
import argparse
import copy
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

WS = re.compile(r"\s+")


def norm(s):
    return WS.sub("", str(s or "")).lower()


def load_vocab(path):
    profile = (os.environ.get("V30_VOCAB_PROFILE") or "paike").strip()
    base_dir = os.path.join(ROOT, "s3_categories")
    if profile and profile != "paike":
        base_dir = os.path.join(base_dir, profile)
        pv = os.path.join(base_dir, "paike_vocab.json")
        if os.path.exists(pv):
            path = pv
    v = json.load(open(path, encoding="utf-8"))["categories"]
    over = json.load(open(os.path.join(base_dir, "vocab_overrides.json"),
                          encoding="utf-8")).get("add", {}) if os.path.exists(
        os.path.join(base_dir, "vocab_overrides.json")) else {}
    cues = json.load(open(os.path.join(base_dir, "category_cues.json"),
                          encoding="utf-8"))
    items = json.load(open(os.path.join(base_dir, "category_items.json"),
                           encoding="utf-8"))
    names = list(v) + [n for n in over if n not in v]
    out = []
    for n in names:
        aliases = list((v.get(n) or {}).get("aliases") or []) + list((over.get(n) or {}).get("aliases") or [])
        c = cues.get(n) or {}
        it = items.get(n) or {}
        entry = {"name": n,
                 "aliases": it.get("aliases") or aliases,
                 "cues": it.get("cues") or c.get("cues") or [],
                 "excludes": it.get("excludes") or c.get("excludes") or []}
        if it.get("items"):
            entry["items"] = it["items"]
        if it.get("units"):
            entry["units"] = it["units"]
        out.append(entry)
    return out


def build_messages(prompt, preamble, examples, user_payload):
    system = preamble.strip() + "\n\n" + prompt.strip()
    msgs = [{"role": "system", "content": system}]
    for i, ex in enumerate(examples):
        msgs.append({"role": "user", "content":
                     "示例 %d（vocab 为节选，chunks 为节选）：\n%s" % (
                         i + 1, json.dumps({k: ex[k] for k in ("doc_meta", "category_vocab", "chunks")},
                                           ensure_ascii=False))})
        msgs.append({"role": "assistant", "content": json.dumps(ex["expected"], ensure_ascii=False)})
    msgs.append({"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)})
    return msgs


def call(base_url, model, messages, schema, timeout=900):
    body = {"model": model, "messages": messages, "temperature": 0, "top_p": 0.8,
            "presence_penalty": 0, "max_tokens": 8192,
            "chat_template_kwargs": {"enable_thinking": False}}
    if schema:
        body["structured_outputs"] = {"json": schema}  # vLLM V1; guided_json is ignored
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


def gold_categories(gold_dir):
    """Gold = categories with status ok (or non-empty evidence).
    not_found categories are kept in S4 for completeness and must NOT count as S3 misses."""
    out = []
    for p in glob.glob(os.path.join(gold_dir, "categories", "*.json")):
        o = json.load(open(p, encoding="utf-8"))
        if o.get("status") == "ok" or (o.get("evidence") or []):
            out.append(os.path.splitext(os.path.basename(p))[0])
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--index", default=os.path.join(REPO, "V2/data/b1_183_index"))
    ap.add_argument("--gold", default=os.path.join(REPO, "V2/data/b1_183_s4"))
    ap.add_argument("--vocab", default=os.path.join(
        REPO, "V2/backend/services/orchestration/data/v2_profile/paike_vocab.json"))
    ap.add_argument("--base-url", default="http://127.0.0.1:9989/v1")
    ap.add_argument("--model", default="Qwen4-35B-A3B-NVFP4")
    ap.add_argument("--recall-pass", type=int, default=0, help="1=再做一次漏检复核")
    ap.add_argument("--final", type=int, default=1,
                    help="1=冻结模式：不按 cues 删类别、不算 gold 指标，模型输出即最终结果")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    t_start = time.time()
    index_path = os.path.join(a.index, a.doc, "structure_chunks.json")
    doc = json.load(open(index_path, encoding="utf-8"))
    chunks = doc.get("chunks") or []
    meta = doc.get("doc_meta") or {}
    vocab = load_vocab(a.vocab)
    prompt = open(os.path.join(ROOT, "s3_categories", "prompt.md"), encoding="utf-8").read()
    preamble = open(os.path.join(ROOT, "_shared", "system_preamble.md"), encoding="utf-8").read()
    schema = json.load(open(os.path.join(ROOT, "s3_categories", "schema.json"), encoding="utf-8"))
    examples = [json.loads(l) for l in open(os.path.join(ROOT, "s3_categories", "examples.jsonl"),
                                            encoding="utf-8") if l.strip()]

    payload = {"doc_meta": {"doc_id": a.doc, "title": meta.get("title") or doc.get("title") or "",
                            "standard_no": str(meta.get("标准编号") or doc.get("standard_no") or ""),
                            "scope": str(meta.get("范围") or doc.get("scope") or "")},
               "category_vocab": vocab,
               "chunks": [{"chunk_id": c.get("chunk_id"), "type": c.get("chunk_type"),
                           "title": c.get("title") or "", "text": c.get("text") or "",
                           **({"html": c.get("html")} if c.get("html") else {})} for c in chunks]}
    msgs = build_messages(prompt, preamble, examples, payload)

    raw, call_sec, usage = call(a.base_url, a.model, msgs, schema)
    pred = parse_json(raw)

    # one deterministic repair pass on obvious errors
    vocab_names = {v["name"] for v in vocab}
    index = {c.get("chunk_id"): c for c in chunks}
    cues_map = {v["name"]: [t for t in ([v["name"]] + list(v.get("aliases") or []) + list(v.get("cues") or [])) if t]
                for v in vocab}

    def hits_cues(name, ev):
        terms = cues_map.get(name) or []
        if not terms:
            return True
        blob = " ".join(validate.plain(index[x]) for x in ev)
        return any(validate.norm(t) and validate.norm(t) in blob for t in terms)

    def validate_pred(p):
        errs = []
        if not isinstance(p, dict):
            return [{"code": "NOT_JSON"}]
        validate.check_s3(p, index, errs)
        for i, c in enumerate(p.get("categories") or []):
            if c.get("name") not in vocab_names:
                errs.append({"code": "NAME_NOT_IN_VOCAB", "path": "categories[%d].name" % i,
                             "detail": str(c.get("name"))})
        return errs

    def problems(p):
        if not isinstance(p, dict):
            return ["输出不是 JSON 对象"]
        probs = []
        cats = p.get("categories") or []
        if len(cats) > 25:
            probs.append("categories 有 %d 个，远超文档实际，禁止枚举词表" % len(cats))
        for e in validate_pred(p):
            code, path, detail = e.get("code"), e.get("path"), e.get("detail")
            if code == "NAME_NOT_IN_VOCAB":
                probs.append("categories 出现词表外名称 %s，必须移到 unknown" % detail)
            else:
                probs.append("%s @ %s %s（必须修正：chunk_id 必须存在，quote 必须原文子串）" % (
                    code, path, detail))
        return probs

    probs = problems(pred)
    if probs:
        repair = list(msgs) + [{"role": "assistant", "content": raw},
                               {"role": "user", "content":
                                "上次输出有误：" + "；".join(probs) +
                                "。只修正这些错误，重新输出完整 JSON；不要新增文档中未出现的类别。"}]
        raw2, sec2, usage2 = call(a.base_url, a.model, repair, schema)
        call_sec += sec2
        pred = parse_json(raw2)
        out_extra = {"repair": probs, "repair_s": sec2}
    else:
        out_extra = {}

    # deterministic cleanup: drop cross_standard entries whose quote is not verbatim
    dropped = []
    if isinstance(pred, dict):
        for i, c in enumerate(pred.get("categories") or []):
            keep = []
            for cs in c.get("cross_standard") or []:
                cid = cs.get("evidence") or []
                q = validate.norm(cs.get("quote"))
                ok = bool(cid) and all(x in index for x in cid) and any(q and q in validate.plain(index[x]) for x in cid)
                if ok:
                    keep.append(cs)
                else:
                    dropped.append({"cat": c.get("name"), "standard": cs.get("standard"),
                                    "quote": str(cs.get("quote"))[:60]})
            c["cross_standard"] = keep
    if dropped:
        out_extra["cs_dropped"] = dropped

    # recall pass: ask for categories that were missed
    if a.recall_pass and isinstance(pred, dict):
        cur = [c.get("name") for c in pred.get("categories") or []]
        recall_msgs = list(msgs) + [
            {"role": "assistant", "content": json.dumps(pred, ensure_ascii=False)},
            {"role": "user", "content":
             "复核：文档中还有哪些“被要求执行”的类别没有被列出？只输出遗漏项，"
             "name 必须来自 category_vocab，evidence 必须来自 chunks；没有遗漏就输出 {\"missing\": []}。"}]
        recall_schema = {"type": "object", "properties": {"missing": {"type": "array", "items": {
            "type": "object", "properties": {"name": {"type": "string"},
                                             "evidence": {"type": "array", "items": {"type": "string"}},
                                             "reason": {"type": "string"}},
            "required": ["name", "evidence"]}}}, "required": ["missing"]}
        raw3, sec3, _ = call(a.base_url, a.model, recall_msgs, recall_schema)
        call_sec += sec3
        m = parse_json(raw3) or {}
        added, rejected = [], []
        cur_unknown = {u.get("name") for u in pred.get("unknown") or []}

        for it in m.get("missing") or []:
            name, ev = it.get("name"), [x for x in (it.get("evidence") or []) if x in index]
            if not name or not ev:
                continue
            if name in vocab_names:
                if name in cur:
                    continue
                if not hits_cues(name, ev):
                    rejected.append({"name": name, "why": "no_cue_hit", "evidence": ev[:3]})
                    continue
                pred["categories"].append({"name": name, "confidence": 0.85, "evidence": ev[:3],
                                           "cross_standard": [], "reason": "recall pass (cue hit)"})
                cur.append(name)
                added.append(name)
            elif name not in cur_unknown:
                pred.setdefault("unknown", []).append({"name": name, "evidence": ev[:3],
                                                       "cross_standard": [], "reason": "recall pass"})
                cur_unknown.add(name)
                added.append(name)
        out_extra["recall_added"] = added
        out_extra["recall_rejected"] = rejected
        out_extra["recall_s"] = sec3

    # safety net: drop categories with no textual support anywhere in the document
    # (disabled in --final mode: model output is the final result)
    cue_dropped = []
    if not a.final and isinstance(pred, dict):
        doc_blob = " ".join(validate.plain(c) for c in chunks)

        def supported(name):
            terms = cues_map.get(name) or []
            if not terms:
                return True
            return any(validate.norm(t) and validate.norm(t) in doc_blob for t in terms)

        keep = []
        for c in pred.get("categories") or []:
            name = c.get("name")
            if supported(name):
                keep.append(c)
            else:
                cue_dropped.append({"name": name, "why": "no_doc_support"})
        if cue_dropped:
            pred["categories"] = keep
            out_extra["cue_dropped"] = cue_dropped

    out = {"doc": a.doc, "elapsed_s": round(time.time() - t_start, 1), "call_s": call_sec,
           "usage": usage, "pred": pred, "raw": raw[:2000], **out_extra}
    if pred is not None:
        out["validation"] = validate_pred(pred)
        if not a.final:
            gold = set(gold_categories(os.path.join(a.gold, a.doc)))
            pred_cats = {c.get("name") for c in pred.get("categories") or []}
            pred_unknown = {u.get("name") for u in pred.get("unknown") or []}
            identified = pred_cats | pred_unknown
            gold_missing_vocab = gold - vocab_names
            out["metrics"] = {
                "gold": sorted(gold),
                "pred_categories": sorted(pred_cats),
                "pred_unknown": sorted(pred_unknown),
                "recall": round(len(gold & identified) / max(1, len(gold)), 3),
                "precision": round(len(pred_cats & gold) / max(1, len(pred_cats)), 3),
                "gold_not_in_vocab": sorted(gold_missing_vocab),
                "unknown_hit": (round(len(gold_missing_vocab & pred_unknown) / len(gold_missing_vocab), 3)
                                if gold_missing_vocab else None),
                "missed": sorted(gold - identified),
                "extra_categories": sorted(pred_cats - gold),
            }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
