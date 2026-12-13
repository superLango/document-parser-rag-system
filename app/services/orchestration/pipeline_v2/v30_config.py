"""V30 config service: vocabulary & stage requirements backed by v30 files (source of truth)."""
from __future__ import annotations

import json
import os
import tempfile

import yaml

V30 = os.getenv("V30_ROOT", "/v30")
ITEMS = os.path.join(V30, "s3_categories", "category_items.json")
CUES = os.path.join(V30, "s3_categories", "category_cues.json")
BASE_VOCAB = os.path.join(V30, "s3_categories", "paike_vocab.json")
RULES = os.path.join(V30, "s5_b1_tableplan", "config", "rules.yaml")
MERGES = os.path.join(V30, "s5_b2_supplement", "config", "method_overrides.json")
PLAN_OVERLAY = os.path.join(V30, "s5_b1_tableplan", "config", "category_requirements.json")


def _pick_base_vocab():
    candidates = [
        os.getenv("V30_VOCAB_PATH") or "",
        os.path.join(V30, "s3_categories", "paike_vocab.json"),
        os.path.join(V30, "V2/backend/services/orchestration/data/v2_profile/paike_vocab.json"),
        os.path.join(V30, "data/v2_profile/paike_vocab.json"),
        "/app/services/orchestration/data/v2_profile/paike_vocab.json",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return candidates[1]


BASE_VOCAB = _pick_base_vocab()


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        if path.endswith(".yaml") or path.endswith(".yml"):
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
        else:
            json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _item_meta(cat_entry):
    return cat_entry.get("item_meta") or {}


def get_vocab(kind, q="", limit=2000):
    keyword = (q or "").strip().lower()
    items = _load(ITEMS, {})
    base = _load(BASE_VOCAB, {})
    base_items = base.get("items") or {}
    base_methods = base.get("methods") or {}
    rows = []
    if kind == "category":
        for cat, data in items.items():
            data = data or {}
            aliases = data.get("aliases") or []
            if keyword and keyword not in cat.lower() and not any(keyword in str(a).lower() for a in aliases):
                continue
            rows.append({"category": cat, "canonical_name": cat, "family": "",
                         "aliases": aliases,
                         "fields": {"items": data.get("items") or [],
                                    "units": data.get("units") or [],
                                    "cues": data.get("cues") or [],
                                    "excludes": data.get("excludes") or []}})
    elif kind == "item":
        for cat, data in items.items():
            meta = _item_meta(data or {})
            for name in (data or {}).get("items") or []:
                m = meta.get(name) or {}
                aliases = m.get("aliases") or []
                if keyword and keyword not in str(name).lower() and not any(keyword in str(a).lower() for a in aliases):
                    continue
                rows.append({"category": cat, "item": name, "aliases": aliases,
                             "unit": m.get("unit") or ""})
    elif kind == "method":
        for code, m in base_methods.items():
            cats = m.get("categories") or ([m.get("primary_category")] if m.get("primary_category") else [])
            for cat in (cats or [""]):
                name = m.get("name") or code
                if keyword and keyword not in name.lower() and keyword not in code.lower():
                    continue
                rows.append({"category": cat, "method": name,
                             "standard_no": m.get("standard_no") or code,
                             "aliases": m.get("aliases") or []})
    rows.sort(key=lambda r: (r.get("category") or "", r.get("item") or r.get("method") or ""))
    return {"items": rows[:limit], "total": len(rows), "type": kind}


def put_vocab(kind, entries):
    items = _load(ITEMS, {})
    base = _load(BASE_VOCAB, {})
    n = 0
    if kind == "category":
        for e in entries:
            cat = str(e.get("category") or e.get("canonical_name") or "").strip()
            if not cat:
                continue
            old = items.get(cat) or {}
            fields = e.get("fields") or {}
            items[cat] = {
                "items": fields.get("items") or old.get("items") or [],
                "units": fields.get("units") or old.get("units") or [],
                "aliases": e.get("aliases") or old.get("aliases") or [],
                "cues": fields.get("cues") or old.get("cues") or [],
                "excludes": fields.get("excludes") or old.get("excludes") or [],
                "source": old.get("source") or "ui",
                "item_meta": old.get("item_meta") or {},
            }
            n += 1
        _save(ITEMS, items)
        cues = _load(CUES, {})
        for cat, data in items.items():
            cues[cat] = {"aliases": data.get("aliases") or [],
                         "cues": data.get("cues") or [],
                         "excludes": data.get("excludes") or []}
        _save(CUES, cues)
    elif kind == "item":
        per = {}
        for e in entries:
            per.setdefault(e.get("category") or "", []).append(e)
        for cat, rows in per.items():
            if not cat:
                continue
            data = items.get(cat) or {"items": [], "units": [], "aliases": [cat], "cues": [cat],
                                      "excludes": [], "source": "ui"}
            meta = data.get("item_meta") or {}
            names = []
            for e in rows:
                name = str(e.get("item") or "").strip()
                if not name:
                    continue
                names.append(name)
                meta[name] = {"unit": e.get("unit") or "", "aliases": e.get("aliases") or []}
            data["items"] = names
            data["item_meta"] = meta
            items[cat] = data
            n += 1
        _save(ITEMS, items)
    elif kind == "method":
        methods = base.get("methods") or {}
        for e in entries:
            name = str(e.get("method") or "").strip()
            code = str(e.get("standard_no") or e.get("code") or "").strip()
            if not code and name:
                code = next((k for k, m in methods.items()
                             if str(m.get("name") or "") == name), name)
            if not code:
                continue
            old = methods.get(code) or {}
            cat = e.get("category")
            methods[code] = {
                "code": code,
                "name": e.get("method") or old.get("name") or code,
                "standard_no": code,
                "aliases": e.get("aliases") or old.get("aliases") or [],
                "unit": old.get("unit") or "",
                "family": old.get("family") or "method",
                "facets": old.get("facets") or {"categories": [cat] if cat else []},
                "primary_category": cat or old.get("primary_category") or "",
                "categories": [cat] if cat else (old.get("categories") or []),
            }
            n += 1
        base["methods"] = methods
        _save(BASE_VOCAB, base)
    return {"updated": n, "type": kind}


def get_requirements(stage, category):
    if stage == "evidence":
        cues = _load(CUES, {}).get(category) or {}
        return {"stage": stage, "category": category, "value": cues}
    if stage == "plan":
        try:
            with open(RULES, encoding="utf-8") as f:
                rules = yaml.safe_load(f) or {}
        except Exception:
            rules = {}
        value = dict((rules.get("category_requirements") or {}).get(category) or {})
        overlay = _load(PLAN_OVERLAY, {})
        value.update((overlay.get(category) or {}))
        return {"stage": stage, "category": category, "value": value}
    if stage == "supplement":
        data = _load(MERGES, {})
        value = (data.get("categories") or {}).get(category) or {}
        return {"stage": stage, "category": category, "value": value}
    return {"stage": stage, "category": category, "value": {}}


def put_requirements(stage, category, value):
    if stage == "evidence":
        cues = _load(CUES, {})
        cues[category] = value or {}
        _save(CUES, cues)
        return {"updated": 1}
    if stage == "plan":
        overlay = _load(PLAN_OVERLAY, {})
        overlay[category] = value or {}
        _save(PLAN_OVERLAY, overlay)
        return {"updated": 1, "overlay": "category_requirements.json"}
    if stage == "supplement":
        data = _load(MERGES, {})
        data.setdefault("categories", {})[category] = value or {}
        _save(MERGES, data)
        return {"updated": 1}
    return {"updated": 0, "error": "read-only stage"}
