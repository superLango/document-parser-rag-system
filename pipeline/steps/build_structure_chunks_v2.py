#!/usr/bin/env python3
"""Structure-aware chunk index built DIRECTLY from OCR structured output.

No document_index.json, no legacy Bxxxx block ids.
Chunk index stores only chunk_id/text/html; page/block/bbox provenance is separate.
"""
import argparse
import json
import pathlib
import re

try:
    from table_ir import table_ir_from_html as _local_table_ir
except Exception:
    _local_table_ir = None

HEADING = re.compile(r"^\s*#{1,6}\s+")
CLAUSE_NO = re.compile(r"^\s*(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+、)")


def clean(v):
    if isinstance(v, dict):
        v = v.get("text") or v.get("content") or ""
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _math_text(s):
    s = str(s or "")
    return (s.replace("\\leqslant", "≤").replace("\\geqslant", "≥")
             .replace("\\leq", "≤").replace("\\geq", "≥")
             .replace("\\times", "×").replace("\\pm", "±"))


def _extract_text(node):
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, (int, float)):
        return str(node)
    if isinstance(node, list):
        return " ".join(x for x in (_extract_text(n) for n in node) if x)
    if isinstance(node, dict):
        t = node.get("type")
        if t in ("table_caption", "table_body", "image"):
            return ""
        if "content" in node:
            return _extract_text(node.get("content"))
        if "text" in node:
            return _extract_text(node.get("text"))
    return ""


def flatten_content(content):
    texts = []
    html = ""
    caption = ""
    for c in content or []:
        if isinstance(c, str):
            tx = _extract_text(c)
            if tx:
                texts.append(tx)
            continue
        t = c.get("type")
        if t == "table_caption":
            caption = _extract_text(c.get("content"))
        elif t == "table_body":
            html = str(c.get("content") or "")
        elif t == "table":
            caption = _extract_text(c.get("content"))
        else:
            tx = _extract_text(c)
            if tx:
                texts.append(tx)
    text = _math_text(" ".join(texts))
    text = re.sub(r"\s+", " ", text).strip()
    return text, html, caption



def table_ir_from_html(html):
    if _local_table_ir is None or not html:
        return None
    try:
        return _local_table_ir(html)
    except Exception:
        return None



ELEM_RE = re.compile(r"^[A-Z][a-z]?$")


def build_table_model(ir):
    """Structural normalization of a table, not value extraction."""
    if not isinstance(ir, dict):
        return None
    rows = [
        [clean(cell.get("text")) for cell in row]
        for row in (ir.get("rows") or [])
    ]
    if not rows:
        return None
    model = {
        "header_rows": ir.get("header_rows") or [0],
        "header_paths": ir.get("header_paths") or [],
        "row_count": len(rows),
    }
    blocks = []
    i = 0
    while i < len(rows) - 1:
        head, content = rows[i], rows[i + 1]
        if any(x == "元素" for x in head) and any("含量" in x for x in content):
            names, values = [], []
            for col in range(1, max(len(head), len(content))):
                name = head[col] if col < len(head) else ""
                value = content[col] if col < len(content) else ""
                if ELEM_RE.fullmatch(name) and value:
                    names.append(name)
                    values.append(value)
            if names:
                blocks.append({"name_row": i, "value_row": i + 1,
                               "items": list(zip(names, values))})
                i += 2
                continue
        i += 1
    if len(blocks) >= 2:
        model["orientation"] = "multi_block"
        model["blocks"] = blocks
        return model

    # Wide table: identify columns that are dimensions/conditions, not items.
    dims, conds = [], []
    for col, path in enumerate(model["header_paths"]):
        text = " ".join(path) if isinstance(path, (list, tuple)) else str(path)
        low = text.lower()
        if any(x in low for x in ("厚度", "尺寸", "规格", "级别", "等级", "区域", "检查方", "牌号")):
            dims.append({"col": col, "name": text})
        if any(x in low for x in ("温度", "°c", "℃", "条件")):
            conds.append({"col": col, "name": text})
    model.update({"orientation": "wide", "dimension_columns": dims,
                  "condition_columns": conds})
    return model

def build_units(structured_path):
    d = json.loads(pathlib.Path(structured_path).read_text(encoding="utf-8"))
    units = []
    for page in d.get("pages") or []:
        page_idx = int(page.get("page_idx") or 0) + 1
        for b in page.get("blocks") or []:
            text, html, caption = flatten_content(b.get("content") or [])
            typ = str(b.get("type") or "")
            if typ == "table":
                if not html:
                    continue
                units.append({
                    "kind": "table", "page": page_idx, "block_index": b.get("index"),
                    "bbox": b.get("bbox"), "text": caption or text,
                    "caption": caption or text, "html": html,
                    "table_ir": table_ir_from_html(html),
                })
                _unit = units[-1]
                _unit["table_model"] = build_table_model(_unit.get("table_ir"))
                continue
            if not text:
                continue
            units.append({
                "kind": "heading" if typ in ("doc_title", "paragraph_title") or HEADING.match(text) or CLAUSE_NO.match(text) else "text",
                "page": page_idx, "block_index": b.get("index"),
                "bbox": b.get("bbox"), "text": text,
            })
    return units


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--structured", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--doc-id", default="")
    ap.add_argument("--max-chars", type=int, default=5000)
    a = ap.parse_args()
    units = build_units(a.structured)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    chunks = []
    seq = 0

    def add(kind, title, section_path, members):
        nonlocal seq
        seq += 1
        prefix = "TBL" if kind == "table" else "SEC" if kind == "section" else "FAL"
        cid = "%s_%05d" % (prefix, seq)
        text = "\n".join(m["text"] for m in members if m.get("text"))
        rec = {"chunk_id": cid, "chunk_type": kind, "title": title,
               "section_path": section_path, "text": text}
        if kind == "table" and members:
            rec["html"] = members[0].get("html") or ""
            rec["table_ir"] = members[0].get("table_ir")
            rec["table_model"] = members[0].get("table_model")
        chunks.append(rec)

    current_title = ""
    current_path = ""
    current = []

    def flush():
        nonlocal current
        if not current:
            return
        text = "\n".join(m["text"] for m in current)
        if len(text) <= a.max_chars:
            add("section", current_title, current_path, current)
        else:
            buf = []; size = 0
            for m in current:
                if buf and size + len(m["text"]) > a.max_chars:
                    add("section", current_title, current_path, buf)
                    buf = []; size = 0
                buf.append(m); size += len(m["text"])
            if buf:
                add("section", current_title, current_path, buf)
        current = []

    for u in units:
        if u["kind"] == "heading":
            flush()
            current_title = u["text"][:160]
            current_path = u["text"][:240]
            current = [u]
            continue
        if u["kind"] == "table":
            flush()
            add("table", u.get("caption") or "table", current_path, [u])
            continue
        current.append(u)
    flush()

    # provenance: chunk_id -> source page/block/bbox, no legacy block ids
    prov = {}
    for c in chunks:
        prov[c["chunk_id"]] = []
    idx = 0
    for c in chunks:
        # rebuild source refs from members by matching order is not stored; use a
        # separate mapping generated below instead.
        pass

    # rebuild chunks with refs
    chunks2 = []
    seq = 0
    current = []
    current_title = ""
    current_path = ""

    def add2(kind, title, path, members):
        nonlocal seq
        seq += 1
        prefix = "TBL" if kind == "table" else "SEC" if kind == "section" else "FAL"
        cid = "%s_%05d" % (prefix, seq)
        text = "\n".join(m["text"] for m in members if m.get("text"))
        rec = {"chunk_id": cid, "chunk_type": kind, "title": title,
               "section_path": path, "text": text,
               "source_refs": [{"page": m["page"], "block_index": m["block_index"],
                                "bbox": m["bbox"]} for m in members]}
        if kind == "table":
            rec["html"] = members[0].get("html") or ""
            rec["table_ir"] = members[0].get("table_ir")
            rec["table_model"] = members[0].get("table_model")
        chunks2.append(rec)

    def flush2():
        nonlocal current
        if not current:
            return
        text = "\n".join(m["text"] for m in current)
        if len(text) <= a.max_chars:
            add2("section", current_title, current_path, current)
        else:
            buf = []; size = 0
            for m in current:
                if buf and size + len(m["text"]) > a.max_chars:
                    add2("section", current_title, current_path, buf)
                    buf = []; size = 0
                buf.append(m); size += len(m["text"])
            if buf:
                add2("section", current_title, current_path, buf)
        current = []

    for u in units:
        if u["kind"] == "heading":
            flush2()
            current_title = u["text"][:160]
            current_path = u["text"][:240]
            current = [u]
        elif u["kind"] == "table":
            flush2()
            add2("table", u.get("caption") or "table", current_path, [u])
        else:
            current.append(u)
    flush2()

    tree = {"doc_id": a.doc_id or pathlib.Path(a.structured).stem,
            "chunks": chunks2,
            "stats": {"chunks": len(chunks2), "source_units": len(units),
                      "table_chunks": sum(1 for c in chunks2 if c["chunk_type"] == "table")}}
    (out / "structure_chunks.json").write_text(json.dumps(tree, ensure_ascii=False, indent=1), encoding="utf-8")
    with (out / "chunk_index.jsonl").open("w", encoding="utf-8") as f:
        for c in chunks2:
            entry = {k: c.get(k) for k in
                     ("chunk_id", "chunk_type", "title", "section_path", "text", "html")}
            if c.get("table_ir"):
                entry["table_ir"] = c["table_ir"]
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    provenance = {c["chunk_id"]: c.get("source_refs") or [] for c in chunks2}
    (out / "chunk_provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(tree["stats"], ensure_ascii=False))


if __name__ == "__main__":
    main()
