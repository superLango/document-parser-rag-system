#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Category item-vocabulary helpers shared by S5-B1 (normalization lives in B1)."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SYM_ALIAS = {"δ5": "A", "δ5%": "A", "A5": "A", "σb": "Rm", "UTS": "Rm",
             "Rp0.2": "Rp0.02", "ψ": "Z"}
PREFERRED = {"抗拉强度": "Rm", "屈服强度": "Rp0.02", "断后伸长率": "A", "断面收缩率": "Z"}


def load_vocab(category):
    try:
        items = json.load(open(os.path.join(ROOT, "s3_categories", "category_items.json"), encoding="utf-8"))
        return [str(x) for x in (items.get(category) or {}).get("items") or []]
    except Exception:
        return []


def normalize_name(name, vocab):
    """Map a source item name to the category item vocabulary (B1 responsibility).

    exact -> same core + preferred symbol -> symbol alias -> original.
    """
    name = str(name or "").strip()
    if not name or not vocab:
        return name
    if name in vocab:
        return name
    core = re.split(r"[（(]", name)[0].strip()
    m = re.search(r"[（(]([^）)]+)[）)]", name)
    sym = SYM_ALIAS.get(m.group(1).strip() if m else "", m.group(1).strip() if m else "")
    same_core = [v for v in vocab
                 if re.split(r"[（(]", v)[0].strip() == core or v.startswith(core)]
    if same_core:
        pref = PREFERRED.get(core)
        if pref:
            for v in same_core:
                if pref in v:
                    return v
        if sym:
            for v in same_core:
                if "(%s)" % sym in v or "（%s）" % sym in v:
                    return v
        for v in same_core:
            if re.search(r"[（(][^）)]+[）)]", v):
                return v
        return same_core[0]
    if sym:
        for v in vocab:
            if "(%s)" % sym in v or "（%s）" % sym in v:
                return v
    return name
