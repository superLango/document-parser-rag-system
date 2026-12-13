#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic validator for S5-B2 ClauseSupplementAgent output."""
import json
import re

REQ_FIELDS = {"材料牌号", "试验方法", "取样数量", "取样位置", "取样方向", "取样说明", "试验温度"}
NOT_VALUE = re.compile(r"^(见|按|参照)\s*[0-9A-Za-z]")


def plain(ch):
    ch = ch or {}
    parts = [str(ch.get("title") or ""), str(ch.get("text") or ""),
             str(ch.get("html") or ""), str(ch.get("table_ir") or "")]
    return " ".join(parts)


def check_b2(pred, chunks, errors=None):
    errs = errors if errors is not None else []
    idx = {c.get("chunk_id"): c for c in chunks}

    def add(code, path, detail):
        errs.append({"code": code, "path": path, "detail": str(detail)[:80]})

    if not isinstance(pred, dict):
        add("NOT_JSON", "$", "")
        return errs
    for i, r in enumerate(pred.get("clause_records") or []):
        rid, cid, q = r.get("record_id"), r.get("chunk_id"), r.get("quote")
        if not isinstance(rid, str) or not re.match(r"^CL_SEC_[0-9]{5}_[0-9]+$", rid):
            add("BAD_RECORD_ID", "clause_records[%d]" % i, rid)
        if cid not in idx:
            add("CHUNK_MISSING", "clause_records[%d]" % i, cid)
        elif q and q not in plain(idx[cid]):
            add("QUOTE_NOT_FOUND", "clause_records[%d]" % i, q)
        if not r.get("项目名称"):
            add("EMPTY_ITEM", "clause_records[%d]" % i, "")
        v = str(r.get("标准要求") or "")
        if not v or NOT_VALUE.match(v):
            add("NOT_A_REQUIREMENT", "clause_records[%d]" % i, v)
        if r.get("record_type") not in ("requirement", "conditional"):
            add("BAD_RECORD_TYPE", "clause_records[%d]" % i, r.get("record_type"))
        if r.get("confidence") not in ("high", "medium", "low"):
            add("BAD_CONFIDENCE", "clause_records[%d]" % i, r.get("confidence"))
        m, n = str(r.get("试验方法") or ""), str(r.get("项目名称") or "")
        if ("冲击" in n or "AKU" in n.upper()) and "4161" in m:
            add("METHOD_MISMATCH", "clause_records[%d]" % i, m)
        if "断裂韧" in n and "229" in m:
            add("METHOD_MISMATCH", "clause_records[%d]" % i, m)
    for i, s in enumerate(pred.get("supplements") or []):
        fields = s.get("fields") or {}
        if not fields:
            add("EMPTY_FIELDS", "supplements[%d]" % i, "")
        for k in fields:
            if k not in REQ_FIELDS:
                add("BAD_FIELD", "supplements[%d]" % i, k)
        loc = str(fields.get("取样位置") or "").strip()
        if re.match(r"^(GB/?T|ISO|ASTM|EN\s|JIS|DIN)", loc, re.I):
            add("POSITION_IS_METHOD", "supplements[%d]" % i, loc)
        src = s.get("source") or {}
        cid, q = src.get("chunk_id"), src.get("quote")
        if cid not in idx:
            add("CHUNK_MISSING", "supplements[%d]" % i, cid)
            continue
        if not q or q not in plain(idx[cid]):
            add("QUOTE_NOT_FOUND", "supplements[%d]" % i, q)
            continue
        for k, v in fields.items():
            nv = re.sub(r"\s+", "", str(v or "")).lower()
            nq = re.sub(r"\s+", "", str(q or "")).lower()
            if v and nv not in nq:
                add("VALUE_NOT_IN_SOURCE", "supplements[%d]" % i, "%s=%s" % (k, v))
        if s.get("confidence") not in ("high", "medium", "low"):
            add("BAD_CONFIDENCE", "supplements[%d]" % i, s.get("confidence"))
    for i, g in enumerate(pred.get("gaps") or []):
        if not g.get("field") or not g.get("reason"):
            add("BAD_GAP", "gaps[%d]" % i, json.dumps(g, ensure_ascii=False))
    return errs


if __name__ == "__main__":
    import sys
    pred = json.load(open(sys.argv[1], encoding="utf-8"))
    chunks = json.load(open(sys.argv[2], encoding="utf-8"))["chunks"]
    errs = check_b2(pred, chunks)
    print(json.dumps(errs, ensure_ascii=False, indent=2))
