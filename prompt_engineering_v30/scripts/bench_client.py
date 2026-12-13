#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simple concurrent benchmark: TTFT + output tok/s."""
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = sys.argv[1]
MODEL = sys.argv[2]
N = int(sys.argv[3])
C = int(sys.argv[4])
PT = int(sys.argv[5])
OT = int(sys.argv[6])

WORDS = ("material chemistry mechanical properties sampling test method acceptance "
         "standard requirement grade forging bar heat treatment tensile impact hardness").split()


def make_prompt(n_words):
    return ("Extract structured records from the following technical specification and "
            "output JSON only. " + " ".join(random.choice(WORDS) for _ in range(n_words)))


def one(i):
    prompt = make_prompt(PT)
    t0 = time.time()
    ttft = None
    text = []
    usage = {}
    with requests.post(BASE + "/chat/completions", json={
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0, "max_tokens": OT, "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False},
    }, stream=True, timeout=600) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            s = line.decode("utf-8", "replace")
            if not s.startswith("data: "):
                continue
            s = s[6:]
            if s == "[DONE]":
                break
            try:
                d = json.loads(s)
            except Exception:
                continue
            if d.get("usage"):
                usage = d["usage"]
            for ch in d.get("choices") or []:
                delta = ch.get("delta") or {}
                if delta.get("content"):
                    if ttft is None:
                        ttft = time.time() - t0
                    text.append(delta["content"])
    return {"ttft": ttft, "latency": time.time() - t0,
            "out_tokens": int(usage.get("completion_tokens") or len(text)),
            "in_tokens": int(usage.get("prompt_tokens") or 0)}


def main():
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=C) as ex:
        res = list(ex.map(one, range(N)))
    wall = time.time() - t0
    out = sum(r["out_tokens"] for r in res)
    tin = sum(r["in_tokens"] for r in res)
    ttfts = [r["ttft"] for r in res if r["ttft"]]
    lat = [r["latency"] for r in res]
    print(json.dumps({
        "model": MODEL, "n": N, "concurrency": C, "in_words": PT, "max_out": OT,
        "wall_s": round(wall, 2), "out_tokens": out, "in_tokens": tin,
        "output_tps": round(out / wall, 2),
        "input_tps": round(tin / wall, 2),
        "mean_ttft_ms": round(1000 * sum(ttfts) / len(ttfts), 1) if ttfts else None,
        "mean_latency_s": round(sum(lat) / len(lat), 2),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
