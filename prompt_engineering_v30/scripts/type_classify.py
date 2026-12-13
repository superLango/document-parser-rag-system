#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Model-based table type classifier (P1-P13) for B1 candidate tables."""
import json
import os
import re
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = os.path.join(ROOT, "s5_b1_tableplan", "type_classifier_prompt.md")


def _call(base_url, model, system, user, timeout=300):
    body = {"model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": 0, "top_p": 0.8, "max_tokens": 4000}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def _parse(s):
    if not s:
        return None
    s = s.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-z]*\n?", "", s).rstrip("`").strip()
    i, j = s.find("{"), s.rfind("}")
    try:
        return json.loads(s[i:j + 1]) if i >= 0 and j > i else None
    except Exception:
        return None


def classify_tables(base_url, model, category, tables, batch=8):
    """tables: [{'table_id','caption','grid_text'}]; returns {table_id: {type,role,confidence,reason}}"""
    system = open(PROMPT, encoding="utf-8").read()
    out = {}
    for i in range(0, len(tables), batch):
        chunk = tables[i:i + batch]
        payload = {"category": category,
                   "tables": [{"table_id": t["table_id"], "caption": t.get("caption", ""),
                               "grid_text": (t.get("grid_text") or "")[:6000]} for t in chunk]}
        raw = _call(base_url, model, system, json.dumps(payload, ensure_ascii=False))
        d = _parse(raw) or {}
        for x in d.get("tables") or []:
            tid = x.get("table_id")
            if tid:
                out[tid] = {"type": x.get("type") or "",
                            "role": x.get("role") or "data",
                            "confidence": x.get("confidence"),
                            "reason": x.get("reason") or ""}
    return out
