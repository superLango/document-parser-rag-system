#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render a document exactly as specified in _shared/doc_render.md.

All stages must use this function so the prefix cache stays valid.
"""
import json
import re

TAG = re.compile(r"<[^>]+>")


def render_doc(chunks, doc_meta=None):
    """chunks: list of {chunk_id, chunk_type, title, section_path, text, html}."""
    meta = doc_meta or {}
    out = []
    out.append("[doc_meta]")
    for k in ("doc_id", "title", "standard_no", "scope"):
        out.append("%s: %s" % (k, meta.get(k) or ""))
    out.append("")
    out.append("[chunks]")
    for c in chunks:
        out.append("#%s %s %s %s" % (c.get("chunk_id") or "",
                                     c.get("chunk_type") or c.get("type") or "",
                                     c.get("section_path") or "",
                                     c.get("title") or ""))
        out.append(str(c.get("text") or ""))
        if (c.get("chunk_type") or c.get("type")) == "table" and c.get("html"):
            out.append(str(c.get("html") or ""))
        out.append("")
    return "\n".join(out)


def load_doc(index_path):
    o = json.load(open(index_path, encoding="utf-8"))
    return o.get("chunks") or [], o.get("doc_meta") or {}


if __name__ == "__main__":
    import sys
    chunks, meta = load_doc(sys.argv[1])
    text = render_doc(chunks, meta)
    print(text[:2000])
    print("\n--- chars", len(text), "est_tokens", int(len(text) * 0.6))
