#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用 S3 直调：给定 v10 索引，输出 categories.json（供 S4 使用）。"""
import argparse
import json
import os
import pathlib
import re
import time
import urllib.request

REPO = pathlib.Path(os.environ.get("EXTRACT_BASE", pathlib.Path(__file__).resolve().parents[2]))
API = os.environ.get("EXTRACT_LLM_URL", "http://127.0.0.1:9988/v1/chat/completions")
MODEL = "Qwen3.6-35B-A3B-NVFP4"


def candidates(fields_path):
    cfg = json.loads(pathlib.Path(fields_path).read_text(encoding="utf-8"))
    return [k for k, v in cfg.items() if isinstance(v, dict) and v.get("paike_code")]


def item_vocab(names, vocab_path):
    vocab = json.loads(pathlib.Path(vocab_path).read_text(encoding="utf-8"))
    out = {n: [] for n in names}
    for node in (vocab.get("items") or {}).values():
        if not isinstance(node, dict):
            continue
        terms = [node.get("name")] + list(node.get("aliases") or [])
        terms = [str(t).strip() for t in terms if str(t or "").strip()]
        for cat in node.get("categories") or []:
            if cat in out:
                for t in terms:
                    if t not in out[cat]:
                        out[cat].append(t)
    return out


def render_index_compact(index_path):
    idx = json.loads(pathlib.Path(index_path).read_text(encoding="utf-8"))
    lines = []
    for b in idx.get("blocks") or []:
        bid = b.get("id")
        if not bid:
            continue
        if b.get("type") == "table":
            rows = (b.get("table") or {}).get("rows") or []
            body = "\n".join(" | ".join(str(c.get("text") or "") for c in row) for row in rows)
            lines.append("[%s] %s" % (bid, body))
        else:
            lines.append("[%s] %s" % (bid, (b.get("text") or "").strip()))
    return "\n".join(lines)


def render_chunks_compact(chunks_path):
    d = json.loads(pathlib.Path(chunks_path).read_text(encoding="utf-8"))
    lines = []
    for c in d.get("chunks") or []:
        cid = c.get("chunk_id")
        if not cid:
            continue
        body = (c.get("text") or "")[:2500]
        if c.get("html"):
            body += "\n" + str(c.get("html"))[:2500]
        lines.append("[%s] %s %s\n%s" % (
            cid, c.get("chunk_type") or "", c.get("title") or "", body))
    return "\n".join(lines)


def call_llm(system, user, timeout=600):
    payload = {"model": MODEL,
               "messages": [{"role": "system", "content": system},
                            {"role": "user", "content": user}],
               "temperature": 0, "max_tokens": 4096,
               "chat_template_kwargs": {"enable_thinking": False}}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data["choices"][0]["message"].get("content") or "",
            round(time.time() - t0, 1), data.get("usage") or {})


def parse_json(raw):
    raw = (raw or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        o = json.loads(raw)
        return o if isinstance(o, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        try:
            o = json.loads(m.group(0))
            return o if isinstance(o, dict) else None
        except Exception:
            return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index")
    ap.add_argument("--chunks")
    ap.add_argument("--out", required=True)
    ap.add_argument("--doc-id", required=True)
    ap.add_argument("--vocab", default=str(REPO / "fanout" / "paike_vocab.json"))
    ap.add_argument("--fields", default=str(REPO / "fanout" / "paike_category_fields.json"))
    ap.add_argument("--skill", default=str(REPO / "skills" / "category-detection" / "SKILL.md"))
    a = ap.parse_args()

    names = candidates(a.fields)
    vocab_text = "\n".join("%s: %s" % (n, "、".join(its) if its else "（无）")
                           for n, its in item_vocab(names, a.vocab).items())
    skill_text = pathlib.Path(a.skill).read_text(encoding="utf-8")
    system = "\n".join([
        "你是标准文档类别判定器。严格遵守下面的 SKILL。",
        "本次为直调模式（见 SKILL 第 5.1 节）：只输出 JSON，不写文件、不回复 DONE。",
        "输出前请按 SKILL 第 6 节自检（重点规则 9~13：条件分支 / 持久与蠕变 / 探伤 / 组织用词 / 过程性要求）。",
        "===== SKILL START =====",
        skill_text,
        "===== SKILL END =====",
    ])
    user = "\n".join([
        "【候选类别】（只能从这里选，名称完全一致）",
        json.dumps(names, ensure_ascii=False),
        "",
        "【类别项目词表】",
        vocab_text,
        "",
        "【文档结构索引】",
        render_chunks_compact(a.chunks) if a.chunks else render_index_compact(a.index),
        "",
        "按 SKILL 第 3 节契约直接输出 JSON（只输出 JSON）。",
    ])
    content, secs, usage = call_llm(system, user)
    obj = parse_json(content) or {}
    pred, dropped = [], []
    for item in obj.get("categories") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("category") or "").strip()
        if name not in names:
            dropped.append({"category": name, "reason": "not_in_candidates"})
            continue
        ev = item.get("evidence")
        if not isinstance(ev, list) or not ev:
            dropped.append({"category": name, "reason": "no_evidence"})
            continue
        if name not in pred:
            pred.append(name)
    result = {"doc_id": a.doc_id, "categories": pred,
              "standard_info": obj.get("standard_info") or {},
              "dropped": dropped,
              "meta": {"secs": secs, "prompt_tokens": (usage or {}).get("prompt_tokens"),
                       "completion_tokens": (usage or {}).get("completion_tokens"),
                       "json_ok": isinstance(obj, dict)}}
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"doc": a.doc_id, "categories": pred, "dropped": dropped,
                      "secs": secs, "usage": usage}, ensure_ascii=False))


if __name__ == "__main__":
    main()
