#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Category-scoped vocabulary service: item names + method standards.

Source of truth: V2/backend/.../v2_profile/paike_vocab.json
  - items[code]   = {name, aliases, unit, categories}
  - methods[code] = {standard_no, name, aliases, categories}
Merged with s3_categories/category_items.json for categories missing in base
(e.g. 热处理制度).
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
_PROFILE = (os.environ.get("V30_VOCAB_PROFILE") or "paike").strip()
_PROFILE_DIR = os.path.join(ROOT, "s3_categories", _PROFILE) if _PROFILE and _PROFILE != "paike" else ""
_BASE_CANDIDATES = [
    os.environ.get("V30_VOCAB_PATH") or "",
    os.path.join(_PROFILE_DIR, "paike_vocab.json") if _PROFILE_DIR else "",
    os.path.join(ROOT, "s3_categories", "paike_vocab.json"),
    os.path.join(REPO, "V2/backend/services/orchestration/data/v2_profile/paike_vocab.json"),
]
BASE = next((p for p in _BASE_CANDIDATES if p and os.path.exists(p)), _BASE_CANDIDATES[0])
ITEMS_JSON = os.path.join(_PROFILE_DIR or os.path.join(ROOT, "s3_categories"), "category_items.json")

_CACHE: dict | None = None

STD_RE = re.compile(
    r"(GB/T|GB|ASTM|ISO|HB|JB/T|YB/T|Q/[A-Za-z0-9.\-]+|AMS|ASTM)\s*([0-9]+(?:\.[0-9]+)*)\s*[-—–]\s*(\d{2,4})"
)
TYPE_NORM = {"GB": "GB", "GB/T": "GB/T", "HB": "HB", "JB/T": "JB/T", "YB/T": "YB/T",
             "ISO": "ISO", "ASTM": "ASTM", "AMS": "AMS"}


def _load() -> dict:
    global _CACHE
    if _CACHE is None:
        with open(BASE, encoding="utf-8") as f:
            _CACHE = json.load(f)
    return _CACHE


def _year(y: str) -> int:
    v = int(y)
    if v >= 100:
        return v
    return 1900 + v if v >= 30 else 2000 + v


def _base_std(text: str) -> str | None:
    m = re.search(r"(GB/T|GB|ASTM|ISO|HB|JB/T|YB/T|Q/[A-Za-z0-9.\-]+|AMS)\s*([0-9]+(?:\.[0-9]+)*)", str(text or ""))
    if not m:
        return None
    typ = TYPE_NORM.get(m.group(1), m.group(1))
    return "%s %s" % (typ, m.group(2))


def _norm_std(text: str) -> tuple[str, int] | None:
    m = STD_RE.search(str(text or ""))
    if not m:
        return None
    typ = TYPE_NORM.get(m.group(1), m.group(1))
    return "%s %s" % (typ, m.group(2)), _year(m.group(3))


def _cat_ok(entry: dict, category: str) -> bool:
    cats = entry.get("categories") or []
    if category in cats:
        return True
    prim = entry.get("primary_category") or ""
    return prim == category


def items_for(category: str) -> list[dict]:
    """Category-scoped item vocab: [{name, aliases, unit}] (deduped)."""
    out, seen = [], set()
    base = _load()
    for code, it in (base.get("items") or {}).items():
        if not _cat_ok(it, category):
            continue
        name = str(it.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "aliases": [str(a) for a in (it.get("aliases") or [])],
                    "unit": str(it.get("unit") or "")})
    try:
        with open(ITEMS_JSON, encoding="utf-8") as f:
            extra = json.load(f).get(category) or {}
        for name in extra.get("items") or []:
            name = str(name).strip()
            if name and name not in seen:
                seen.add(name)
                out.append({"name": name, "aliases": [], "unit": ""})
    except Exception:
        pass
    return out


def methods_for(category: str) -> list[dict]:
    """Category-scoped method vocab: [{standard_no, name, aliases, year}]."""
    out, seen = [], set()
    base = _load()
    for code, m in (base.get("methods") or {}).items():
        if not _cat_ok(m, category):
            continue
        std = str(m.get("standard_no") or "").strip()
        parsed = _norm_std(std) or _norm_std(m.get("name") or "")
        if not parsed:
            continue
        key = (parsed[0], parsed[1])
        if key in seen:
            continue
        seen.add(key)
        out.append({"standard_no": std or parsed[0], "name": str(m.get("name") or ""),
                    "aliases": [str(a) for a in (m.get("aliases") or [])], "year": parsed[1]})
    return out


def norm_item(name: str, category: str) -> str:
    """Map source item name to category vocab; fall back to original."""
    raw = str(name or "").strip()
    if not raw:
        return raw
    vocab = items_for(category)
    names = [v["name"] for v in vocab]
    if raw in names:
        return raw
    low = raw.lower()
    # alias / symbol exact
    for v in vocab:
        if low in [str(a).strip().lower() for a in v["aliases"]]:
            return v["name"]
    # core match (strip parenthesis)
    core = re.split(r"[（(]", raw)[0].strip()
    for v in vocab:
        vcore = re.split(r"[（(]", v["name"])[0].strip()
        if core and (vcore == core or v["name"].startswith(core)):
            return v["name"]
    return raw


def latest_method(std_text: str, category: str) -> str:
    """If std_text matches category method vocab, return its latest version; else original."""
    raw = str(std_text or "").strip()
    if not raw:
        return raw
    base = _base_std(raw)
    if not base:
        return raw
    same = []
    for m in methods_for(category):
        pbase = _base_std(m["standard_no"]) or _base_std(m["name"])
        if not pbase:
            continue
        if pbase == base or pbase.startswith(base + ".") or base.startswith(pbase + "."):
            same.append((int(m.get("year") or 0), m["standard_no"]))
    if not same:
        return raw
    best = max(same, key=lambda x: x[0])[1]
    return best


if __name__ == "__main__":
    import sys
    cat = sys.argv[1] if len(sys.argv) > 1 else "室温拉伸"
    print("items", len(items_for(cat)))
    print("methods", len(methods_for(cat)))
    print("sample methods", methods_for(cat)[:5])
    print("norm_item 抗拉强度 ->", norm_item("抗拉强度", cat))
    print("latest GB/T 228 ->", latest_method("GB/T 228", cat))
