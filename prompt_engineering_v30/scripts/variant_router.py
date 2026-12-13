#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Model-based variant router: pick category variant by reading the table."""
import json
import re
import urllib.request

SYSTEM = """你是表格变体路由器。给定类别、表格 grid 和该类别全部变体目录，
选出最匹配的一个变体；没有匹配则返回 null 并标记 new_variant。
只输出 JSON，不要解释。"""


def _call(base_url, model, user, timeout=300):
    body = {"model": model,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": user}],
            "temperature": 0, "top_p": 0.8, "max_tokens": 1500}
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


def route(base_url, model, category, grid_text, variants):
    """variants: [{'id','description','example_grid'?}]; returns dict or None."""
    catalog = []
    for v in variants:
        catalog.append({"id": v["id"], "description": v.get("description", ""),
                        "example": (v.get("example_grid") or "")[:1500]})
    user = json.dumps({"category": category,
                       "variants": catalog,
                       "table_grid": grid_text[:6000]}, ensure_ascii=False)
    return _parse(_call(base_url, model, user))
