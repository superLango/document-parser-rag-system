#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Call Qwen4 (non-thinking) through an OpenAI-compatible endpoint.

Skeleton: fill endpoint/model/schema wiring; keep params as below.
"""
import json
import os

DEFAULT_BASE = os.environ.get("QWEN4_BASE", "http://127.0.0.1:9989/v1")
DEFAULT_MODEL = os.environ.get("QWEN4_MODEL", "Qwen4-35B-A3B-NVFP4")


def call(system, user, schema=None, base=None, model=None, max_tokens=16384, timeout=600):
    """Return (content, usage). Non-thinking, temp=0, optional guided decoding."""
    from openai import OpenAI

    client = OpenAI(base_url=base or DEFAULT_BASE, api_key=os.environ.get("QWEN4_KEY", "EMPTY"))
    kwargs = {
        "model": model or DEFAULT_MODEL,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0,
        "top_p": 0.8,
        "presence_penalty": 0,
        "max_tokens": max_tokens,
        "timeout": timeout,
        "extra_body": {
            "chat_template_kwargs": {"enable_thinking": False},
            "top_k": 20,
        },
    }
    if schema is not None:
        # vLLM guided decoding (xgrammar). Field name may vary by version:
        #   extra_body.guided_json / response_format={"type":"json_schema", ...}
        kwargs["extra_body"]["guided_json"] = schema
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content, (resp.usage.model_dump() if resp.usage else {})


if __name__ == "__main__":
    print(call("只输出 JSON。", "返回 {\"ok\": true}"))
