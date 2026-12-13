#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic validators for prompt_engineering_v30 stages.

Skeleton: schema checks are TODO; business checks are implemented for the
rules that are already frozen (chunk ids, quote substring, enums, refs).
"""
import argparse
import json
import re
import sys

WS = re.compile(r"\s+")
TAG = re.compile(r"<[^>]+>")
FIELDS = {"材料牌号", "项目名称", "标准要求", "单位", "试验方法", "尺寸厚度",
          "试样状态", "取样位置", "取样方向", "试验温度", "取样数量", "取样说明"}
HEAT = {"材料牌号", "工序名称", "工艺名称", "项目大类", "保温温度", "保温时间",
        "升温速率", "降温速率", "装炉温度", "出炉温度", "冷却介质", "介质温度"}
ALL_FIELDS = FIELDS | HEAT


def norm(s):
    s = TAG.sub(" ", str(s or ""))
    s = s.replace("–", "-").replace("—", "-")
    return WS.sub("", s).lower()


def plain(chunk):
    return norm(" ".join([str(chunk.get("title") or ""), str(chunk.get("text") or ""),
                          TAG.sub(" ", str(chunk.get("html") or ""))]))


def load_chunks(path):
    o = json.load(open(path, encoding="utf-8"))
    chunks = o.get("chunks") or []
    return {c["chunk_id"]: c for c in chunks}


def err(errors, code, path, detail=""):
    errors.append({"code": code, "path": path, "detail": detail})


def _check_cs(cs_list, chunks, path, errors):
    for k, c in enumerate(cs_list or []):
        p = "%s.cross_standard[%d]" % (path, k)
        if not str(c.get("standard") or "").strip():
            err(errors, "CS_NO_STANDARD", p)
        if c.get("scope") not in ("full", "partial"):
            err(errors, "CS_SCOPE", p, str(c.get("scope")))
        ev = c.get("evidence") or []
        if not ev:
            err(errors, "CS_NO_EVIDENCE", p)
        for cid in ev:
            if cid not in chunks:
                err(errors, "CHUNK_MISSING", p + ".evidence", cid)
        q = str(c.get("quote") or "")
        if len(q) > 120:
            err(errors, "QUOTE_LONG", p + ".quote", str(len(q)))
        if q and ev and all(cid in chunks for cid in ev):
            if not any(norm(q) in plain(chunks[cid]) for cid in ev):
                err(errors, "QUOTE_NOT_FOUND", p + ".quote", q[:40])


def check_s3(pred, chunks, errors):
    seen = set()
    for i, c in enumerate(pred.get("categories") or []):
        name = c.get("name")
        if not name:
            err(errors, "EMPTY_NAME", "categories[%d].name" % i)
        if name in seen:
            err(errors, "DUP_CATEGORY", "categories[%d].name" % i, name)
        seen.add(name)
        for cid in c.get("evidence") or []:
            if cid not in chunks:
                err(errors, "CHUNK_MISSING", "categories[%d].evidence" % i, cid)
        _check_cs(c.get("cross_standard"), chunks, "categories[%d]" % i, errors)
    for u in pred.get("unknown") or []:
        if u.get("name") in seen:
            err(errors, "UNKNOWN_OVERLAP", "unknown", str(u.get("name")))
        for cid in u.get("evidence") or []:
            if cid not in chunks:
                err(errors, "CHUNK_MISSING", "unknown.evidence", cid)
        _check_cs(u.get("cross_standard"), chunks, "unknown[%s]" % u.get("name"), errors)


def check_s4(pred, chunks, errors):
    ev_ids = set()
    for i, e in enumerate(pred.get("evidence") or []):
        cid = e.get("chunk_id")
        if cid not in chunks:
            err(errors, "CHUNK_MISSING", "evidence[%d].chunk_id" % i, cid)
            continue
        ev_ids.add(cid)
        if e.get("kind") != ("table" if cid.startswith("TBL_") else "section"):
            err(errors, "KIND_MISMATCH", "evidence[%d].kind" % i, cid)
        if e.get("role") not in ("data", "supplement"):
            err(errors, "ROLE", "evidence[%d].role" % i, str(e.get("role")))
        q = str(e.get("quote") or "")
        if len(q) > 120:
            err(errors, "QUOTE_LONG", "evidence[%d].quote" % i, str(len(q)))
        if norm(q) and norm(q) not in plain(chunks[cid]):
            err(errors, "QUOTE_NOT_FOUND", "evidence[%d].quote" % i, q[:40])
        for f in e.get("used_for_fields") or []:
            if f not in ALL_FIELDS:
                err(errors, "FIELD_INVALID", "evidence[%d].used_for_fields" % i, f)
    for field, refs in (pred.get("field_evidence") or {}).items():
        if field not in ALL_FIELDS:
            err(errors, "FIELD_INVALID", "field_evidence", field)
        for j, r in enumerate(refs or []):
            cid = r.get("chunk_id")
            if cid not in chunks:
                err(errors, "CHUNK_MISSING", "field_evidence[%s][%d]" % (field, j), cid)
            elif norm(r.get("quote")) and norm(r.get("quote")) not in plain(chunks[cid]):
                err(errors, "QUOTE_NOT_FOUND", "field_evidence[%s][%d]" % (field, j), str(r.get("quote"))[:40])
    for i, c in enumerate(pred.get("cross_standard") or []):
        if c.get("chunk_id") not in ev_ids:
            err(errors, "CS_NOT_IN_EVIDENCE", "cross_standard[%d]" % i, c.get("chunk_id"))
        if not str(c.get("standard") or "").strip():
            err(errors, "CS_NO_STANDARD", "cross_standard[%d]" % i)
    status = pred.get("status")
    if status == "ok" and not (pred.get("evidence") or []):
        err(errors, "EMPTY_OK", "status")
    if status == "not_found" and (pred.get("evidence") or []):
        err(errors, "NOT_FOUND_WITH_EVIDENCE", "status")


def check_b1(pred, chunks, errors):
    if pred.get("contract_version") != "v1.1":
        err(errors, "CONTRACT_VERSION", "contract_version")
    ev = {e.get("chunk_id") for e in pred.get("_evidence") or []}
    for i, p in enumerate(pred.get("plans") or []):
        tid = p.get("table_id")
        if tid not in chunks:
            err(errors, "CHUNK_MISSING", "plans[%d].table_id" % i, tid)
        if ev and tid not in ev:
            err(errors, "TABLE_NOT_IN_EVIDENCE", "plans[%d].table_id" % i, tid)
        for j, b in enumerate(p.get("blocks") or []):
            rr, cr = b.get("row_range"), b.get("col_range")
            if not (isinstance(rr, list) and len(rr) == 2 and rr[0] <= rr[1]):
                err(errors, "ROW_RANGE", "plans[%d].blocks[%d]" % (i, j))
            if not (isinstance(cr, list) and len(cr) == 2 and cr[0] <= cr[1]):
                err(errors, "COL_RANGE", "plans[%d].blocks[%d]" % (i, j))


def check_b2(pred, chunks, errors, grades=None):
    grades = set(grades or [])
    for i, s in enumerate(pred.get("supplements") or []):
        src = s.get("source") or {}
        cid = src.get("chunk_id")
        if cid not in chunks:
            err(errors, "CHUNK_MISSING", "supplements[%d].source" % i, cid)
            continue
        cell = str(src.get("cell_text") or "")
        val = str(s.get("value") or "")
        if cell and norm(val) not in norm(cell):
            err(errors, "VALUE_NOT_IN_CELL", "supplements[%d].value" % i, val)
        if s.get("field") == "材料牌号" and grades and val not in grades:
            err(errors, "GRADE_NOT_IN_LIST", "supplements[%d].value" % i, val)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["s3", "s4", "s5_b1", "s5_b2"])
    ap.add_argument("--pred", required=True)
    ap.add_argument("--doc-index", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    chunks = load_chunks(a.doc_index)
    pred = json.load(open(a.pred, encoding="utf-8"))
    errors = []
    if a.stage == "s3":
        check_s3(pred, chunks, errors)
    elif a.stage == "s4":
        check_s4(pred, chunks, errors)
    elif a.stage == "s5_b1":
        check_b1(pred, chunks, errors)
    else:
        check_b2(pred, chunks, errors)

    report = {"ok": not errors, "errors": errors}
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
    sys.exit(0 if not errors else 1)


if __name__ == "__main__":
    main()
